"""Three-state machine for AI glasses: ACTIVE, CAPTURE_PAUSED, HARD_STOP.

The state lives in a small JSON file outside the model and outside the agent.
Anyone may move toward more restriction (pause capture, hard stop). Only the
named stop owner may move toward less restriction (resume capture, lift).
A state file that is unreadable or holds an unknown value counts as HARD_STOP.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Optional


class GlassesState(str, Enum):
    ACTIVE = "ACTIVE"
    CAPTURE_PAUSED = "CAPTURE_PAUSED"
    HARD_STOP = "HARD_STOP"

    def __str__(self) -> str:
        return self.value


EVENTS = ("pause_capture", "resume_capture", "hard_stop", "lift")


class GlassesEvent(str, Enum):
    PAUSE_CAPTURE = "pause_capture"
    RESUME_CAPTURE = "resume_capture"
    HARD_STOP = "hard_stop"
    LIFT = "lift"

    def __str__(self) -> str:
        return self.value


@dataclass
class StateRecord:
    state: Optional[GlassesState]      # None when unreadable or unknown
    before_hard_stop: Optional[str] = None
    changed_by: str = ""
    reason: str = ""
    ts: float = 0.0
    readable: bool = True
    missing: bool = False
    problem: str = ""


def atomic_write_json(path: Path, data: dict) -> None:
    """Write JSON to a temp file in the same folder, then replace the target."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, sort_keys=True)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class StateStore:
    def __init__(self, path: str | os.PathLike):
        self.path = Path(path)

    def read(self) -> StateRecord:
        if not self.path.exists():
            return StateRecord(state=None, missing=True, readable=True, problem="state file missing")
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("state file is not an object")
            state = GlassesState(data["state"])
            before = data.get("before_hard_stop")
            if before is not None and before not in (GlassesState.ACTIVE.value, GlassesState.CAPTURE_PAUSED.value):
                raise ValueError("unknown state before the hard stop")
            return StateRecord(
                state=state,
                before_hard_stop=before,
                changed_by=str(data.get("changed_by", "")),
                reason=str(data.get("reason", "")),
                ts=float(data.get("ts", 0.0) or 0.0),
            )
        except Exception as exc:
            return StateRecord(state=None, readable=False,
                               problem=f"state file unreadable: {exc.__class__.__name__}")

    def write(self, state: GlassesState, by: str, reason: str = "",
              before_hard_stop: Optional[str] = None) -> None:
        atomic_write_json(self.path, {
            "state": GlassesState(state).value,
            "before_hard_stop": before_hard_stop,
            "changed_by": by,
            "reason": reason,
            "ts": time.time(),
        })
