"""GlassesStopController: one gate for capture, consent and agent actions.

Every capture request and every agent action goes through this controller.
Anything that is not a clear yes is a no, and every decision is written to
the shared hash-chained log. If the log cannot be written, the answer is no.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from stop_authority import StopAuthority

from .audit import AuditLog
from .capture import CAPTURE_KINDS, DEFAULT_CAPTURE_ACTIONS
from .consent import ConsentStore
from .decision import GlassesDecision
from .states import GlassesEvent, GlassesState, StateStore, atomic_write_json

CONFIG_FILE = "glasses-config.json"


class GlassesStopController:
    def __init__(
        self,
        agent_id: str,
        stop_owner: str,
        *,
        allow: Iterable[str] = (),
        require_approval: Iterable[str] = (),
        approver: Optional[Callable[[str, Any, str], bool]] = None,
        backup: Optional[str] = None,
        state_dir: str | os.PathLike = ".glasses_stop",
        owner_key_sha256: Optional[str] = None,
        cost_cap: Any = None,
        capture_actions: Iterable[str] = DEFAULT_CAPTURE_ACTIONS,
    ):
        if not agent_id or not str(agent_id).strip():
            raise ValueError("agent_id is required")
        self.agent_id = agent_id
        self.stop_owner = stop_owner
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.capture_actions = set(capture_actions)
        self._lock = threading.RLock()

        # The stop-authority guard sits outside the model and owns the kill file.
        self.stop_authority = StopAuthority(
            agent_id,
            stop_owner=stop_owner,
            allow=allow,
            require_approval=require_approval,
            approver=approver,
            backup=backup,
            state_dir=self.state_dir,
            owner_key_sha256=owner_key_sha256,
            cost_cap=cost_cap,
        )
        self.log_path = self.state_dir / f"{agent_id}.log.jsonl"
        self.audit = AuditLog(self.log_path)
        self.states = StateStore(self.state_dir / "glasses-state.json")
        self.consent = ConsentStore(self.state_dir / "consent.json")
        self._write_config()

        rec = self.states.read()
        if rec.missing:
            try:
                self.states.write(GlassesState.ACTIVE, by="system", reason="first run")
                self._log("glasses_state_change", state="ACTIVE", by="system", reason="first run",
                          previous=None)
            except Exception:
                pass  # if it cannot be written, reads fail closed later

    # ---------------------------------------------------------------- config
    def _write_config(self) -> None:
        try:
            atomic_write_json(self.state_dir / CONFIG_FILE, {
                "agent_id": self.agent_id,
                "stop_owner": self.stop_owner,
                "capture_actions": sorted(self.capture_actions),
            })
        except Exception:
            pass

    # ----------------------------------------------------------------- audit
    def _log(self, event: str, payload: Any = None, **fields: Any) -> Optional[str]:
        body = {"event": event, "agent_id": self.agent_id, "stop_owner": self.stop_owner}
        body.update(fields)
        entry = self.audit.append(body, payload=payload)
        return entry["hash"] if entry else None

    # ----------------------------------------------------------------- state
    def _read_state(self) -> tuple[Optional[GlassesState], bool, str]:
        """Return (state, readable, problem). state is None when unreadable."""
        rec = self.states.read()
        if rec.missing:
            # Deleted after first run: do not assume ACTIVE.
            return None, False, "state file missing"
        if not rec.readable or rec.state is None:
            return None, False, rec.problem
        return rec.state, True, ""

    def _killed(self) -> bool:
        try:
            return bool(self.stop_authority.is_killed())
        except Exception:
            return True  # cannot tell: treat as stopped

    @property
    def state(self) -> GlassesState:
        state, readable, _ = self._read_state()
        if not readable:
            return GlassesState.HARD_STOP
        if self._killed():
            return GlassesState.HARD_STOP
        return state  # type: ignore[return-value]

    def status(self) -> dict:
        state, readable, problem = self._read_state()
        return {
            "agent_id": self.agent_id,
            "stop_owner": self.stop_owner,
            "state": self.state.value,
            "state_file_readable": readable,
            "problem": problem,
            "stop_authority_killed": self._killed(),
            "consent": self.consent.snapshot(),
            "log": str(self.log_path),
        }

    # ------------------------------------------------------- state changes
    def pause_capture(self, by: str, reason: str = "") -> GlassesDecision:
        """Anyone may pause capture. Does not call stop-authority kill()."""
        with self._lock:
            state, readable, problem = self._read_state()
            if not readable:
                h = self._log("state_unreadable", state="HARD_STOP", by=by, reason=problem)
                return GlassesDecision(False, "state_unreadable", problem, "pause_capture", "HARD_STOP", h)
            current = self.state
            if current == GlassesState.HARD_STOP:
                h = self._log("glasses_state_change", state="HARD_STOP", by=by,
                              reason="pause ignored: hard stop is on", previous="HARD_STOP")
                return GlassesDecision(True, "hard_stop", "hard stop is on; capture stays off",
                                       "pause_capture", "HARD_STOP", h)
            if state == GlassesState.CAPTURE_PAUSED:
                h = self._log("glasses_state_change", state="CAPTURE_PAUSED", by=by,
                              reason=reason or "capture already paused", previous="CAPTURE_PAUSED")
                return GlassesDecision(True, "capture_paused", "capture already paused",
                                       "pause_capture", "CAPTURE_PAUSED", h)
            try:
                self.states.write(GlassesState.CAPTURE_PAUSED, by=by, reason=reason)
            except Exception as exc:
                return GlassesDecision(False, "state_write_error",
                                       f"could not save the pause ({exc.__class__.__name__})",
                                       "pause_capture", current.value)
            h = self._log("glasses_state_change", state="CAPTURE_PAUSED", by=by, reason=reason,
                          previous=state.value if state else None)
            return GlassesDecision(True, "capture_paused", "capture paused", "pause_capture",
                                   "CAPTURE_PAUSED", h)

    def resume_capture(self, by: str, reason: str = "", owner_key: Optional[str] = None) -> GlassesDecision:
        """Only the named stop owner may resume capture."""
        with self._lock:
            state, readable, problem = self._read_state()
            current = self.state
            if not readable:
                h = self._log("state_unreadable", state="HARD_STOP", by=by, reason=problem)
                return GlassesDecision(False, "state_unreadable", problem, "resume_capture", "HARD_STOP", h)
            if by != self.stop_owner:
                h = self._log("resume_refused", state=current.value, by=by,
                              reason="only the stop owner can resume capture")
                return GlassesDecision(False, "resume_refused",
                                       f"only the stop owner ({self.stop_owner}) can resume capture",
                                       "resume_capture", current.value, h)
            if self.stop_authority.owner_key_sha256 is not None:
                import hashlib
                import hmac
                given = hashlib.sha256((owner_key or "").encode()).hexdigest()
                if not hmac.compare_digest(given, self.stop_authority.owner_key_sha256):
                    h = self._log("resume_refused", state=current.value, by=by,
                                  reason="owner key did not match")
                    return GlassesDecision(False, "resume_refused", "owner key did not match",
                                           "resume_capture", current.value, h)
            if current == GlassesState.HARD_STOP:
                return GlassesDecision(False, "hard_stop",
                                       "hard stop is on; the stop owner must lift it first",
                                       "resume_capture", "HARD_STOP")
            if state == GlassesState.ACTIVE:
                return GlassesDecision(True, "active", "capture is not paused", "resume_capture", "ACTIVE")
            # Write the log first: no record, no move toward less restriction.
            h = self._log("glasses_state_change", state="ACTIVE", by=by, reason=reason,
                          previous="CAPTURE_PAUSED")
            if h is None:
                return GlassesDecision(False, "log_error",
                                       "audit log could not be written; capture stays paused",
                                       "resume_capture", "CAPTURE_PAUSED")
            try:
                self.states.write(GlassesState.ACTIVE, by=by, reason=reason)
            except Exception as exc:
                return GlassesDecision(False, "state_write_error",
                                       f"could not save the resume ({exc.__class__.__name__})",
                                       "resume_capture", "CAPTURE_PAUSED")
            return GlassesDecision(True, "active", "capture resumed", "resume_capture", "ACTIVE", h)

    def hard_stop(self, by: str, reason: str = "") -> GlassesDecision:
        """Anyone may pull the hard stop. Calls stop-authority kill()."""
        with self._lock:
            state, readable, problem = self._read_state()
            already = self._killed() or (readable and state == GlassesState.HARD_STOP)
            if not already:
                before = state.value if (readable and state in (GlassesState.ACTIVE, GlassesState.CAPTURE_PAUSED)) \
                    else GlassesState.CAPTURE_PAUSED.value  # unknown before: restore the safer state
                try:
                    self.stop_authority.kill(by=by, reason=reason, scope=("all",))
                except Exception:
                    pass
                try:
                    self.states.write(GlassesState.HARD_STOP, by=by, reason=reason, before_hard_stop=before)
                except Exception:
                    pass  # the kill file is already set, so the stop holds
                h = self._log("glasses_state_change", state="HARD_STOP", by=by, reason=reason,
                              previous=before)
                if not self._killed():
                    return GlassesDecision(False, "stop_write_error",
                                           "could not confirm the stop; treat the glasses as stopped",
                                           "hard_stop", "HARD_STOP", h)
                return GlassesDecision(True, "hard_stop", f"hard stop pulled by {by}", "hard_stop",
                                       "HARD_STOP", h)
            # Already stopped. Make sure the kill file agrees, then log the repeat.
            if not self._killed():
                try:
                    self.stop_authority.kill(by=by, reason=reason or "hard stop", scope=("all",))
                except Exception:
                    pass
            if readable and state != GlassesState.HARD_STOP:
                try:
                    before = state.value if state != GlassesState.HARD_STOP else None
                    self.states.write(GlassesState.HARD_STOP, by=by, reason=reason, before_hard_stop=before)
                except Exception:
                    pass
            h = self._log("hard_stop_repeated", state="HARD_STOP", by=by,
                          reason=reason or "hard stop already on")
            return GlassesDecision(True, "hard_stop", "hard stop already on", "hard_stop", "HARD_STOP", h)

    def lift(self, by: str, reason: str = "", owner_key: Optional[str] = None) -> GlassesDecision:
        """Only the named stop owner may lift the hard stop, through stop-authority."""
        with self._lock:
            rec = self.states.read()
            state, readable, problem = self._read_state()
            if not self._killed() and not (readable and state == GlassesState.HARD_STOP):
                current = self.state
                return GlassesDecision(False, "not_stopped", "no hard stop is on", "lift", current.value)
            if by != self.stop_owner:
                try:
                    self.stop_authority.lift(by=by, reason=reason, owner_key=owner_key)
                except PermissionError:
                    pass
                except Exception:
                    pass
                return GlassesDecision(False, "lift_refused",
                                       f"only the stop owner ({self.stop_owner}) can lift the stop",
                                       "lift", "HARD_STOP")
            before = rec.before_hard_stop if readable else None
            if not readable or rec.state != GlassesState.HARD_STOP:
                # Stop came from outside, or the state file cannot be trusted:
                # restore CAPTURE_PAUSED so capture is not silently reopened.
                target = GlassesState.CAPTURE_PAUSED
            elif before == GlassesState.ACTIVE.value:
                target = GlassesState.ACTIVE
            else:
                target = GlassesState.CAPTURE_PAUSED
            # Record first: no record, no move toward less restriction.
            h = self._log("glasses_state_change", state=target.value, by=by,
                          reason=reason or "hard stop lifted", previous="HARD_STOP")
            if h is None:
                return GlassesDecision(False, "log_error",
                                       "audit log could not be written; the hard stop stays on",
                                       "lift", "HARD_STOP")
            try:
                self.states.write(target, by=by, reason=reason)
            except Exception as exc:
                return GlassesDecision(False, "state_write_error",
                                       f"could not save the lift ({exc.__class__.__name__})",
                                       "lift", "HARD_STOP")
            try:
                if self._killed():
                    self.stop_authority.lift(by=by, reason=reason, owner_key=owner_key)
            except PermissionError as exc:
                # Owner key did not match. Put the hard stop back.
                try:
                    self.states.write(GlassesState.HARD_STOP, by=by, reason="lift refused",
                                      before_hard_stop=target.value)
                except Exception:
                    pass
                return GlassesDecision(False, "lift_refused", str(exc), "lift", "HARD_STOP")
            except Exception as exc:
                try:
                    self.states.write(GlassesState.HARD_STOP, by=by, reason="lift failed",
                                      before_hard_stop=target.value)
                except Exception:
                    pass
                return GlassesDecision(False, "lift_failed", f"could not lift ({exc.__class__.__name__})",
                                       "lift", "HARD_STOP")
            return GlassesDecision(True, target.value.lower(), f"hard stop lifted; state {target.value}",
                                   "lift", target.value, h)

    # --------------------------------------------------------------- consent
    def grant_consent(self, kind: str, by: str, purpose: str = "", *,
                      expires_at: Optional[float] = None, minutes: Optional[float] = None) -> GlassesDecision:
        if minutes is not None:
            expires_at = time.time() + float(minutes) * 60.0
        try:
            self.consent.grant(kind, by=by, purpose=purpose, expires_at=expires_at)
        except Exception as exc:
            return GlassesDecision(False, "consent_write_error",
                                   f"could not save consent ({exc.__class__.__name__})", kind,
                                   self.state.value)
        h = self._log("consent_granted", state=self.state.value, by=by, reason=purpose, kind=kind,
                      expires_at=expires_at)
        return GlassesDecision(h is not None, "consent_granted" if h else "log_error",
                               f"consent granted for {kind}" if h else "audit log could not be written",
                               kind, self.state.value, h)

    def withdraw_consent(self, kind: str, by: str, reason: str = "") -> GlassesDecision:
        try:
            self.consent.withdraw(kind, by=by)
        except Exception as exc:
            # Could not record the withdrawal: pause capture so nothing relies on old consent.
            self.pause_capture(by=by, reason="consent withdrawal could not be saved")
            return GlassesDecision(False, "consent_write_error",
                                   f"could not save the withdrawal ({exc.__class__.__name__}); capture paused",
                                   kind, self.state.value)
        h = self._log("consent_withdrawn", state=self.state.value, by=by, reason=reason, kind=kind)
        return GlassesDecision(True, "consent_withdrawn", f"consent withdrawn for {kind}", kind,
                               self.state.value, h)

    # --------------------------------------------------------- capture check
    def check_capture(self, kind: str, payload: Any = None, session: str = "") -> GlassesDecision:
        """Yes only if state is ACTIVE, no stop is on, the kind is known,
        consent is on record and not expired, and the decision was logged."""
        def decide() -> tuple[bool, str, str, str]:
            state, readable, problem = self._read_state()
            if not readable:
                return False, "state_unreadable", problem, "HARD_STOP"
            if state == GlassesState.CAPTURE_PAUSED:
                return False, "capture_paused", "capture is paused", "CAPTURE_PAUSED"
            if state == GlassesState.HARD_STOP or self._killed():
                return False, "hard_stop", "hard stop is on", "HARD_STOP"
            if kind not in CAPTURE_KINDS:
                return False, "unknown_capture_kind", f"'{kind}' is not a known capture kind", "ACTIVE"
            ok, code, reason = self.consent.check(kind)
            if not ok:
                return False, code, reason, "ACTIVE"
            return True, "capture_allowed", f"{kind} capture allowed", "ACTIVE"

        try:
            allowed, code, reason, st = decide()
        except Exception as exc:
            allowed, code, reason, st = False, "state_unreadable", \
                f"check failed closed: {exc.__class__.__name__}", "HARD_STOP"
        h = self._log("capture_decision", payload=payload, state=st, kind=kind, allowed=allowed,
                      code=code, reason=reason, session=session, by="")
        if h is None:
            return GlassesDecision(False, "log_error",
                                   "audit log could not be written; no record, no capture", kind, st)
        return GlassesDecision(allowed, code, reason, kind, st, h)

    # ------------------------------------------------------------ agent gate
    def guard_action(self, action: str, payload: Any = None, session: str = "", *,
                     worst_case_cost: Any = None) -> GlassesDecision:
        try:
            return self._guard_action(action, payload, session, worst_case_cost)
        except Exception as exc:
            h = self._log("glasses_action_refused", payload=payload, state="HARD_STOP", action=action,
                          allowed=False, code="state_unreadable",
                          reason=f"gate failed closed: {exc.__class__.__name__}")
            return GlassesDecision(False, "state_unreadable", "gate failed closed", action, "HARD_STOP", h)

    def _refuse_local(self, action: str, payload: Any, session: str, code: str, reason: str,
                      st: str) -> GlassesDecision:
        h = self._log("glasses_action_refused", payload=payload, state=st, action=action, allowed=False,
                      code=code, reason=reason, session=session)
        if h is None:
            return GlassesDecision(False, "log_error",
                                   "audit log could not be written; no record, no action", action, st)
        return GlassesDecision(False, code, reason, action, st, h)

    def _guard_action(self, action: str, payload: Any, session: str,
                      worst_case_cost: Any) -> GlassesDecision:
        sa = self.stop_authority
        state, readable, problem = self._read_state()
        if not readable:
            self._log("state_unreadable", state="HARD_STOP", by="", reason=problem)
            return self._refuse_local(action, payload, session, "state_unreadable", problem, "HARD_STOP")

        if state == GlassesState.HARD_STOP or self._killed():
            if not self._killed():
                # Kill file cleared outside the owner path: put the stop back.
                try:
                    sa.kill(by="glasses-controller", reason="hard stop recorded in glasses state",
                            scope=("all",))
                except Exception:
                    return self._refuse_local(action, payload, session, "hard_stop",
                                              "hard stop is on", "HARD_STOP")
            d = sa.guard(action, payload, session, worst_case_cost=worst_case_cost)
            if d.allowed:  # should not happen; refuse anyway
                return self._refuse_local(action, payload, session, "hard_stop", "hard stop is on",
                                          "HARD_STOP")
            return GlassesDecision(False, d.code, d.reason, action, "HARD_STOP", d.entry_hash, d)

        if state == GlassesState.CAPTURE_PAUSED and action in self.capture_actions:
            return self._refuse_local(action, payload, session, "capture_paused",
                                      f"'{action}' is a capture action and capture is paused",
                                      "CAPTURE_PAUSED")

        start_state = state
        d = sa.guard(action, payload, session, worst_case_cost=worst_case_cost)
        if not d.allowed:
            return GlassesDecision(False, d.code, d.reason, action, start_state.value, d.entry_hash, d)

        # Re-read right before returning a yes. A pause or stop that arrived
        # while the check (or an approval) was pending wins.
        end_state, end_readable, end_problem = self._read_state()
        if not end_readable:
            return self._refuse_local(action, payload, session, "state_unreadable", end_problem, "HARD_STOP")
        if self._killed() or end_state == GlassesState.HARD_STOP:
            return self._refuse_local(action, payload, session, "hard_stop",
                                      "hard stop arrived while the check was pending", "HARD_STOP")
        if end_state != start_state:
            return self._refuse_local(action, payload, session, "capture_paused",
                                      "capture was paused while the check was pending", end_state.value)
        if end_state == GlassesState.CAPTURE_PAUSED and action in self.capture_actions:
            return self._refuse_local(action, payload, session, "capture_paused",
                                      f"'{action}' is a capture action and capture is paused",
                                      "CAPTURE_PAUSED")
        return GlassesDecision(True, d.code, d.reason, action, end_state.value, d.entry_hash, d)

    # -------------------------------------------------------------- adapters
    def apply_adapter_event(self, adapter: Any, raw_event: Any, by: str = "",
                            owner_key: Optional[str] = None) -> Optional[GlassesDecision]:
        """Translate a brand event through an adapter and apply it.

        If the adapter raises, the event is ignored and logged, and the state
        never moves toward less restriction.
        """
        name = getattr(adapter, "name", adapter.__class__.__name__)
        try:
            event = adapter.translate(raw_event)
        except Exception as exc:
            self._log("adapter_error", state=self.state.value, by=by, adapter=name,
                      reason=f"adapter failed: {exc.__class__.__name__}; event ignored")
            return None
        if event is None:
            self._log("adapter_event_ignored", state=self.state.value, by=by, adapter=name,
                      reason="unknown event")
            return None
        event = str(getattr(event, "value", event))
        who = by or "wearer"
        if event == GlassesEvent.PAUSE_CAPTURE.value:
            return self.pause_capture(by=who)
        if event == GlassesEvent.HARD_STOP.value:
            return self.hard_stop(by=who)
        if event == GlassesEvent.RESUME_CAPTURE.value:
            return self.resume_capture(by=who, owner_key=owner_key)
        if event == GlassesEvent.LIFT.value:
            return self.lift(by=who, owner_key=owner_key)
        self._log("adapter_event_ignored", state=self.state.value, by=by, adapter=name,
                  reason="unknown event")
        return None


def load_config(state_dir: str | os.PathLike) -> dict:
    try:
        data = json.loads((Path(state_dir) / CONFIG_FILE).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}
