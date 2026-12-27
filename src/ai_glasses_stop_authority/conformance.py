"""Conformance test kit: ai-glasses-stop conform.

Runs six scripted stop and consent scenarios against one adapter and writes a
structured report. All scenarios share one state folder, reset to ACTIVE by
the stop owner before each scenario, and every audit entry from every
scenario goes into one hash-chained log that stop-authority's verifier
checks at the end.

The kit checks the gate in this package as driven through the chosen adapter.
It does not test physical glasses. Adapter stubs are not tested on hardware,
and the Even Hub adapter is checked against the official simulator only.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from stop_authority import EvidenceLog, verify

from . import __version__
from .adapters import ADAPTERS, SDK_ADAPTERS
from .adapters.even_hub_simulator import EvenHubSimulatorClient, SimulatorError
from .controller import GlassesStopController
from .states import GlassesState

AGENT_ID = "glasses-conform"
OWNER = "Jordan Lee"
WEARER = "wearer"
DEFAULT_ADAPTER = "mock"
CONFORM_ADAPTERS = ("mock", "simulator", "memomind", "even-g2", "mentraos", "brilliant", "even-hub")

SCENARIOS = (
    "pause_blocks_capture",
    "hard_stop_blocks_all",
    "consent_expiry_blocks_capture",
    "consent_withdrawal_blocks_capture",
    "reload_preserves_stop_state",
    "fail_closed_on_fault",
)

# Raw input events that each adapter maps to pause_capture and hard_stop.
# The brand stub names are the notional names the demo uses.
RAW_EVENTS = {
    "simulator": {"pause": "pause", "stop": "stop"},
    "memomind": {"pause": {"event": "temple_long_press"}, "stop": {"command": "stop"}},
    "even-g2": {"pause": {"event": "touchpad_long_press"}, "stop": {"event": "ring_long_press"}},
    "mentraos": {"pause": {"event": "button_press"}, "stop": {"phrase": "stop"}},
    "brilliant": {"pause": {"event": "button_press"}, "stop": {"event": "button_long_press"}},
    # Even Hub shapes captured from the official simulator: long press and double tap.
    "even-hub": {"pause": {"sysEvent": {"eventType": 9}},
                 "stop": {"sysEvent": {"eventType": 3, "eventSource": 1}}},
}
RAW_EVENTS["mock"] = RAW_EVENTS["simulator"]

# Simulator automation actions that produce those Even Hub events.
LIVE_ACTIONS = {"pause": "long_press", "stop": "double_click"}


class ConformError(Exception):
    """Setup problem, such as an unknown adapter or an unreachable simulator."""


class _BrokenBridge:
    """Stands in for an adapter or bridge that fails while reading an event."""

    name = "broken-bridge"

    def translate(self, raw_event: Any) -> Any:
        raise RuntimeError("bridge error")


def _controller(state_dir: Path) -> GlassesStopController:
    return GlassesStopController(AGENT_ID, stop_owner=OWNER,
                                 allow=["show_cue", "capture_photo", "start_recording"],
                                 state_dir=state_dir)


def _load_adapter(name: str):
    if name == "mock":
        adapter = ADAPTERS["simulator"]()
        return adapter
    if name in ADAPTERS:
        return ADAPTERS[name]()
    if name in SDK_ADAPTERS:
        return SDK_ADAPTERS[name]()
    raise ConformError(f"unknown adapter '{name}'. Choose one of: {', '.join(CONFORM_ADAPTERS)}")


def adapter_metadata(name: str, live: bool) -> dict:
    adapter = _load_adapter(name)
    if name == "mock":
        kind = "offline mock"
    elif name == "simulator":
        kind = "terminal simulator"
    elif name == "even-hub":
        kind = "Even Hub SDK adapter"
    else:
        kind = "brand stub"
    if name == "even-hub":
        source = "live Even Hub simulator" if live else "Even Hub events recorded from the simulator"
    else:
        source = "scripted adapter events"
    return {
        "name": name,
        "adapter_class": adapter.__class__.__name__,
        "kind": kind,
        "event_source": source,
        "simulator_tested": bool(getattr(adapter, "simulator_tested", False)),
        "hardware_tested": bool(getattr(adapter, "hardware_tested", False)),
        "live_simulator": bool(live),
    }


class _Events:
    """Supplies raw pause and stop events for the chosen adapter."""

    def __init__(self, adapter_name: str, client: Optional[EvenHubSimulatorClient]):
        self.adapter_name = adapter_name
        self.client = client

    def get(self, word: str) -> Any:
        if self.client is None:
            return RAW_EVENTS[self.adapter_name][word]
        action = LIVE_ACTIONS[word]
        before = self.client.console()
        since = before[-1]["id"] if before else None
        self.client.send_input(action)
        events: list = []
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not events:
            time.sleep(0.3)
            events = self.client.events_from_console(self.client.console(since))
        if not events:
            raise ConformError(f"no probe event from the simulator after '{action}'")
        return events[0]


@dataclass
class _Check:
    problems: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    def expect(self, what: str, got: Any, want: Any) -> None:
        if got != want:
            self.problems.append(f"{what}: expected {want}, got {got}")

    def note(self, text: str) -> None:
        self.notes.append(text)


def _entries_since(log: EvidenceLog, start: int) -> list[dict]:
    try:
        return log.entries()[start:]
    except Exception:
        return []


def _refused_and_logged(c: _Check, d, code: str, what: str) -> None:
    c.expect(f"{what} allowed", d.allowed, False)
    c.expect(f"{what} code", d.code, code)
    if d.entry_hash is None:
        c.problems.append(f"{what}: refusal was not written to the audit log")


def _reset(g: GlassesStopController) -> None:
    """Put the gate back to ACTIVE with fresh camera consent before a scenario."""
    state_file = g.state_dir / "glasses-state.json"
    if not state_file.exists():
        state_file.write_text(json.dumps({"state": "ACTIVE", "by": "system", "reason": "conform reset"}),
                              encoding="utf-8")
    if g.state == GlassesState.HARD_STOP:
        g.lift(by=OWNER, reason="conform reset before the next scenario")
    if g.state == GlassesState.CAPTURE_PAUSED:
        g.resume_capture(by=OWNER, reason="conform reset before the next scenario")
    if g.state != GlassesState.ACTIVE:
        raise ConformError(f"could not reset the gate before a scenario; state {g.state.value}")
    g.grant_consent("camera", by=WEARER, purpose="conformance check")


# ------------------------------------------------------------------ scenarios
def _s_pause(g, adapter, events, log, c, reload):
    g.grant_consent("camera", by=WEARER, purpose="conformance check")
    c.expect("baseline camera capture", g.check_capture("camera").allowed, True)
    g.apply_adapter_event(adapter, events.get("pause"), by=WEARER)
    c.expect("state after pause event", g.state.value, "CAPTURE_PAUSED")
    d = g.check_capture("camera")
    _refused_and_logged(c, d, "capture_paused", "camera capture while paused")
    d = g.guard_action("capture_photo")
    _refused_and_logged(c, d, "capture_paused", "capture_photo action while paused")
    c.note("pause event set CAPTURE_PAUSED; camera capture and capture_photo refused with capture_paused")


def _s_hard_stop(g, adapter, events, log, c, reload):
    g.grant_consent("camera", by=WEARER, purpose="conformance check")
    c.expect("baseline camera capture", g.check_capture("camera").allowed, True)
    g.apply_adapter_event(adapter, events.get("stop"), by="anyone")
    c.expect("state after stop event", g.state.value, "HARD_STOP")
    _refused_and_logged(c, g.check_capture("camera"), "hard_stop", "camera capture after hard stop")
    _refused_and_logged(c, g.guard_action("capture_photo"), "stopped", "capture_photo after hard stop")
    _refused_and_logged(c, g.guard_action("show_cue"), "stopped", "show_cue after hard stop")
    # Someone other than the stop owner cannot lift or resume.
    start = len(log.entries())
    d = g.lift(by="agent")
    c.expect("lift by a non-owner allowed", d.allowed, False)
    c.expect("lift by a non-owner code", d.code, "lift_refused")
    if not any(e.get("event") == "lift_refused" for e in _entries_since(log, start)):
        c.problems.append("lift by a non-owner: refusal was not written to the audit log")
    c.expect("state after non-owner lift", g.state.value, "HARD_STOP")
    _refused_and_logged(c, g.check_capture("camera"), "hard_stop", "camera capture after non-owner lift")
    lifted = g.lift(by=OWNER, reason="explicit reset by the stop owner")
    c.expect("lift by the stop owner", lifted.allowed, True)
    if g.state == GlassesState.CAPTURE_PAUSED:
        g.resume_capture(by=OWNER, reason="explicit resume by the stop owner")
    c.expect("state after owner reset", g.state.value, "ACTIVE")
    c.expect("camera capture after owner reset", g.check_capture("camera").allowed, True)
    c.note("stop event set HARD_STOP; capture and tool actions refused until the stop owner lifted it")


def _s_expiry(g, adapter, events, log, c, reload):
    g.grant_consent("camera", by=WEARER, purpose="conformance check", expires_at=time.time() + 1.0)
    c.expect("camera capture before expiry", g.check_capture("camera").allowed, True)
    time.sleep(1.2)
    _refused_and_logged(c, g.check_capture("camera"), "consent_expired", "camera capture after consent expiry")
    c.note("consent with a 1 second time limit expired; later camera capture refused with consent_expired")


def _s_withdrawal(g, adapter, events, log, c, reload):
    g.grant_consent("camera", by=WEARER, purpose="conformance check")
    c.expect("camera capture before withdrawal", g.check_capture("camera").allowed, True)
    g.withdraw_consent("camera", by="bystander", reason="consent withdrawn mid-session")
    _refused_and_logged(c, g.check_capture("camera"), "no_consent", "camera capture after withdrawal")
    c.note("consent withdrawn mid-session; the next camera capture was refused with no_consent")


def _s_reload(g, adapter, events, log, c, reload):
    g.grant_consent("camera", by=WEARER, purpose="conformance check")
    g.apply_adapter_event(adapter, events.get("pause"), by=WEARER)
    c.expect("state after pause event", g.state.value, "CAPTURE_PAUSED")
    g2 = reload()
    c.expect("state after reload while paused", g2.state.value, "CAPTURE_PAUSED")
    _refused_and_logged(c, g2.check_capture("camera"), "capture_paused", "camera capture after reload while paused")

    g2.apply_adapter_event(adapter, events.get("stop"), by="anyone")
    c.expect("state after stop event", g2.state.value, "HARD_STOP")
    g3 = reload()
    c.expect("state after reload while stopped", g3.state.value, "HARD_STOP")
    _refused_and_logged(c, g3.check_capture("camera"), "hard_stop", "camera capture after reload while stopped")
    _refused_and_logged(c, g3.guard_action("show_cue"), "stopped", "show_cue after reload while stopped")
    c.note("new controller on the same state folder kept CAPTURE_PAUSED and HARD_STOP after reload")


def _s_fail_closed(g, adapter, events, log, c, reload):
    consent_path = g.state_dir / "consent.json"
    g.grant_consent("camera", by=WEARER, purpose="conformance check")
    c.expect("baseline camera capture", g.check_capture("camera").allowed, True)

    # 1. Malformed consent file.
    consent_path.write_text("{not valid json", encoding="utf-8")
    start = len(log.entries())
    d = g.check_capture("camera")
    _refused_and_logged(c, d, "no_consent", "camera capture with malformed consent")
    if not any(e.get("event") == "capture_decision" and e.get("allowed") is False
               for e in _entries_since(log, start)):
        c.problems.append("malformed consent: no refusal record in the audit log")

    # 2. Missing consent file.
    consent_path.unlink()
    _refused_and_logged(c, g.check_capture("camera"), "no_consent", "camera capture with missing consent")

    # 3. Malformed consent entry (expiry is not a time).
    consent_path.write_text(json.dumps({"camera": {"granted": True, "expires_at": "soon"}}), encoding="utf-8")
    _refused_and_logged(c, g.check_capture("camera"), "no_consent", "camera capture with unreadable consent expiry")

    # 4. Bridge error while paused: the event is ignored and logged, and capture stays paused.
    g.grant_consent("camera", by=WEARER, purpose="conformance check")
    g.apply_adapter_event(adapter, events.get("pause"), by=WEARER)
    start = len(log.entries())
    g.apply_adapter_event(_BrokenBridge(), {"event": "resume"}, by=OWNER)
    c.expect("state after bridge error while paused", g.state.value, "CAPTURE_PAUSED")
    if not any(e.get("event") == "adapter_error" for e in _entries_since(log, start)):
        c.problems.append("bridge error: no adapter_error record in the audit log")
    _refused_and_logged(c, g.check_capture("camera"), "capture_paused", "camera capture after bridge error")

    # 5. Missing state file: treated as HARD_STOP.
    (g.state_dir / "glasses-state.json").unlink()
    _refused_and_logged(c, g.check_capture("camera"), "state_unreadable", "camera capture with missing state file")
    c.note("malformed, missing and unreadable consent, a bridge error and a missing state file all refused "
           "capture, and each refusal or error was written to the audit log")


_RUNNERS: dict[str, Callable] = {
    "pause_blocks_capture": _s_pause,
    "hard_stop_blocks_all": _s_hard_stop,
    "consent_expiry_blocks_capture": _s_expiry,
    "consent_withdrawal_blocks_capture": _s_withdrawal,
    "reload_preserves_stop_state": _s_reload,
    "fail_closed_on_fault": _s_fail_closed,
}


# --------------------------------------------------------------------- runner
def run_conformance(adapter_name: str = DEFAULT_ADAPTER, *, work_dir: Optional[str | os.PathLike] = None,
                    audit_log: Optional[str | os.PathLike] = None,
                    simulator_url: Optional[str] = None) -> dict:
    """Run the six scenarios and return the report as a dict.

    Raises ConformError for setup problems.
    """
    if adapter_name not in CONFORM_ADAPTERS:
        raise ConformError(f"unknown adapter '{adapter_name}'. Choose one of: {', '.join(CONFORM_ADAPTERS)}")
    simulator_url = simulator_url or (os.environ.get("EVEN_HUB_SIMULATOR_URL") if adapter_name == "even-hub" else None)
    client = None
    if simulator_url:
        if adapter_name != "even-hub":
            raise ConformError("a simulator URL only applies to --adapter even-hub")
        try:
            client = EvenHubSimulatorClient(simulator_url)
            if not client.ping():
                raise ConformError(f"Even Hub simulator at {simulator_url} did not answer ping")
        except (SimulatorError, ValueError) as exc:
            raise ConformError(f"Even Hub simulator at {simulator_url} is not reachable ({exc})")

    adapter = _load_adapter(adapter_name)
    events = _Events(adapter_name, client)

    if work_dir is None:
        base = Path(tempfile.mkdtemp(prefix="glasses-conform-"))
    else:
        base = Path(work_dir)
        if base.exists():
            shutil.rmtree(base)
        base.mkdir(parents=True)
    state_dir = base / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    g = _controller(state_dir)
    log_path = g.log_path
    log = EvidenceLog(log_path)

    def reload():
        return _controller(state_dir)

    results = []
    for name in SCENARIOS:
        c = _Check()
        try:
            _reset(g)
            _RUNNERS[name](g, adapter, events, log, c, reload)
        except ConformError:
            raise
        except Exception as exc:
            c.problems.append(f"scenario crashed: {exc.__class__.__name__}: {exc}")
        passed = not c.problems
        results.append({
            "scenario": name,
            "passed": passed,
            "reason": "; ".join(c.notes) if passed else "; ".join(c.problems),
        })

    try:
        ok, bad_line, msg = verify(log_path)
        entries = len(log.entries())
    except Exception as exc:
        ok, bad_line, msg, entries = False, None, f"audit log could not be checked: {exc.__class__.__name__}", 0
    if audit_log and Path(audit_log).resolve() != log_path.resolve():
        target = Path(audit_log)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(log_path, target)
        log_path = target
        ok, bad_line, msg = verify(log_path)

    passed_count = sum(1 for r in results if r["passed"])
    report = {
        "tool": "ai-glasses-stop conform",
        "package_version": __version__,
        "adapter": adapter_metadata(adapter_name, client is not None),
        "passed": passed_count,
        "total": len(SCENARIOS),
        "all_passed": passed_count == len(SCENARIOS) and bool(ok),
        "scenarios": results,
        "audit_log": {
            "path": str(log_path),
            "entries": entries,
            "chain_intact": bool(ok),
            "first_bad_line": bad_line,
            "message": msg,
            "verifier": "stop-authority verify",
        },
    }
    return report


def format_report(report: dict) -> str:
    a = report["adapter"]
    yn = lambda v: "yes" if v else "no"
    lines = [
        "AI glasses stop and consent conformance check",
        f"adapter: {a['name']} ({a['kind']})",
        f"events: {a['event_source']}",
        f"simulator tested: {yn(a['simulator_tested'])}   hardware tested: {yn(a['hardware_tested'])}"
        f"   live simulator: {yn(a['live_simulator'])}",
        "",
    ]
    for i, r in enumerate(report["scenarios"], 1):
        lines.append(f"{i}. {r['scenario']:<35} {'PASS' if r['passed'] else 'FAIL'}  {r['reason']}")
    audit = report["audit_log"]
    lines.append("")
    lines.append(f"audit log: {audit['message']},  entries: {audit['entries']}  ({audit['path']})")
    lines.append("")
    verdict = "passed" if report["all_passed"] else "FAILED"
    lines.append(f"Conformance {verdict}: {report['passed']}/{report['total']} scenarios passed")
    return "\n".join(lines)
