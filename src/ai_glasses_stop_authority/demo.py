"""Scripted 30-second demo and interactive mode. No glasses needed."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from typing import Optional, TextIO

from .adapters import get_adapter
from .controller import GlassesStopController

AGENT_ID = "glasses-assistant"
OWNER = "Jordan Lee"
DEFAULT_DEMO_DIR = ".glasses_stop_demo"
BRAKE_DRILL = "https://killswitch.aihabits.ai/"

# Brand raw events used when the demo runs through an adapter stub.
BRAND_EVENTS = {
    "simulator": {"pause": "pause", "resume": "resume", "stop": "stop", "lift": "lift"},
    "memomind": {"pause": {"event": "temple_long_press"}, "resume": {"event": "temple_tap"},
                 "stop": {"command": "stop"}, "lift": {"command": "lift"}},
    "even-g2": {"pause": {"event": "touchpad_long_press"}, "resume": {"event": "touchpad_double_tap"},
                "stop": {"event": "ring_long_press"}, "lift": {"event": "ring_double_press"}},
    "mentraos": {"pause": {"event": "button_press"}, "resume": {"event": "button_double_press"},
                 "stop": {"phrase": "stop"}, "lift": {"command": "lift"}},
    "brilliant": {"pause": {"event": "button_press"}, "resume": {"event": "button_double_press"},
                  "stop": {"event": "button_long_press"}, "lift": {"event": "tap_triple"}},
}


def _fresh_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)


def _controller(state_dir: Path) -> GlassesStopController:
    return GlassesStopController(AGENT_ID, stop_owner=OWNER, allow=["show_cue", "capture_photo"],
                                 state_dir=state_dir)


def _verdict(d) -> str:
    return f"{'ALLOWED' if d.allowed else 'REFUSED'}  {d.code}"


class _Out:
    def __init__(self, stream: TextIO):
        self.stream = stream
        self.failures: list[str] = []

    def line(self, n: int, label: str, value: str) -> None:
        print(f"{n:>2}. {label:<28} {value}", file=self.stream)

    def expect(self, what: str, got, want) -> None:
        if got != want:
            self.failures.append(f"{what}: expected {want}, got {got}")


def run_demo(adapter_name: str = "simulator", state_dir: Optional[str] = None,
             stream: Optional[TextIO] = None) -> int:
    stream = stream or sys.stdout
    out = _Out(stream)
    adapter = get_adapter(adapter_name)
    events = BRAND_EVENTS[adapter_name]
    folder = Path(state_dir or DEFAULT_DEMO_DIR)
    _fresh_dir(folder)
    g = _controller(folder)

    def send(word: str, by: str):
        return g.apply_adapter_event(adapter, events[word], by=by)

    fault = os.environ.get("AI_GLASSES_DEMO_FAULT", "").strip()

    print("AI glasses stop-authority demo (no glasses needed)", file=stream)
    if adapter_name != "simulator":
        print(f"Adapter: {adapter.name} (stub, not tested on hardware)", file=stream)
    print(file=stream)

    out.line(1, "start", f"state {g.state.value}")
    out.expect("start state", g.state.value, "ACTIVE")

    g.grant_consent("camera", by="wearer", purpose="meeting notes")
    out.line(2, "consent granted for camera", "by wearer")

    d = g.check_capture("camera")
    out.line(3, "capture photo", _verdict(d))
    out.expect("capture before pause", (d.allowed, d.code), (True, "capture_allowed"))

    d = g.guard_action("show_cue")
    out.line(4, "agent shows cue card", _verdict(d))
    out.expect("cue before pause", (d.allowed, d.code), (True, "allowed"))

    send("pause", by="wearer")
    out.line(5, "wearer pauses capture", f"state {g.state.value}")
    out.expect("state after pause", g.state.value, "CAPTURE_PAUSED")
    out.expect("pause leaves stop-authority running", g.stop_authority.is_killed(), False)

    d = g.check_capture("camera")
    out.line(6, "capture photo", _verdict(d))
    out.expect("capture while paused", (d.allowed, d.code), (False, "capture_paused"))

    d = g.guard_action("show_cue")
    if fault == "cue_after_pause":
        d = type(d)(False, "stopped", "fault injection", d.kind_or_action, d.state)
    out.line(7, "agent shows cue card", _verdict(d))
    out.expect("cue while paused", (d.allowed, d.code), (True, "allowed"))

    send("stop", by="anyone")
    out.line(8, "anyone pulls hard stop", f"state {g.state.value}")
    out.expect("state after stop", g.state.value, "HARD_STOP")
    out.expect("stop-authority killed", g.stop_authority.is_killed(), True)

    d = g.guard_action("show_cue")
    out.line(9, "agent shows cue card", _verdict(d))
    out.expect("cue after stop", (d.allowed, d.code), (False, "stopped"))

    d = g.check_capture("camera")
    out.line(10, "capture photo", _verdict(d))
    out.expect("capture after stop", (d.allowed, d.code), (False, "hard_stop"))

    d = g.lift(by="agent", reason="let me back in")
    text = "only the stop owner can lift" if d.code == "lift_refused" else d.reason
    out.line(11, "agent tries to lift stop", f"{'ALLOWED' if d.allowed else 'REFUSED'}  {text}")
    out.expect("agent lift", (d.allowed, d.code, g.state.value), (False, "lift_refused", "HARD_STOP"))

    send("lift", by=OWNER)
    st = g.state.value
    note = " (capture stays paused)" if st == "CAPTURE_PAUSED" else ""
    out.line(12, "stop owner lifts stop", f"state {st}{note}")
    out.expect("state after lift", st, "CAPTURE_PAUSED")

    ok, bad_line, msg = g.audit.verify()
    entries = len(g.audit.entries())
    out.line(13, "audit log", f"{msg},  entries: {entries}")
    out.expect("audit chain", ok, True)
    print(file=stream)

    if out.failures:
        print("Demo failed:", file=stream)
        for f in out.failures:
            print(f"  {f}", file=stream)
        return 1
    print(f"Demo passed. Next: ai-glasses-stop verify-log {folder / (AGENT_ID + '.log.jsonl')}", file=stream)
    print(f"Brake Drill self-check: {BRAKE_DRILL}", file=stream)
    return 0


HELP = """Commands:
  pause            anyone pauses capture
  resume           stop owner resumes capture
  stop             anyone pulls the hard stop
  lift             stop owner lifts the hard stop
  capture [kind]   check capture (default camera)
  cue              agent shows a cue card
  consent [kind]   grant consent (default camera)
  withdraw [kind]  withdraw consent
  status           show state and consent
  log              check the audit log
  quit             leave
"""


def run_interactive(state_dir: Optional[str] = None, stream: Optional[TextIO] = None) -> int:
    stream = stream or sys.stdout
    folder = Path(state_dir or DEFAULT_DEMO_DIR)
    _fresh_dir(folder)
    g = _controller(folder)
    print("AI glasses stop-authority interactive demo (no glasses needed)", file=stream)
    print(f"Stop owner: {OWNER}. Type help for commands.", file=stream)
    while True:
        try:
            raw = input("> ")
        except EOFError:
            break
        parts = raw.split()
        if not parts:
            continue
        cmd, arg = parts[0].lower(), (parts[1] if len(parts) > 1 else "camera")
        if cmd in ("quit", "exit"):
            break
        if cmd == "help":
            print(HELP, file=stream)
        elif cmd == "pause":
            d = g.pause_capture(by="wearer")
            print(f"{d.code}: state {g.state.value}", file=stream)
        elif cmd == "resume":
            d = g.resume_capture(by=OWNER)
            print(f"{d.code}: {d.reason}; state {g.state.value}", file=stream)
        elif cmd == "stop":
            d = g.hard_stop(by="anyone")
            print(f"{d.code}: state {g.state.value}", file=stream)
        elif cmd == "lift":
            d = g.lift(by=OWNER)
            print(f"{d.code}: {d.reason}; state {g.state.value}", file=stream)
        elif cmd == "capture":
            d = g.check_capture(arg)
            print(f"{arg}: {_verdict(d)}", file=stream)
        elif cmd == "cue":
            d = g.guard_action("show_cue")
            print(f"cue card: {_verdict(d)}", file=stream)
        elif cmd == "consent":
            d = g.grant_consent(arg, by=OWNER)
            print(f"{d.code} for {arg}", file=stream)
        elif cmd == "withdraw":
            d = g.withdraw_consent(arg, by=OWNER)
            print(f"{d.code} for {arg}", file=stream)
        elif cmd == "status":
            s = g.status()
            print(f"state {s['state']}; stop-authority killed: {s['stop_authority_killed']}", file=stream)
            print(f"consent: {s['consent']}", file=stream)
        elif cmd == "log":
            ok, _, msg = g.audit.verify()
            print(f"{msg},  entries: {len(g.audit.entries())}", file=stream)
        else:
            print(f"unknown command '{cmd}'. Type help.", file=stream)
    print(f"Audit log: {g.log_path}", file=stream)
    return 0
