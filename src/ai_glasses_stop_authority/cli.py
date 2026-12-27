"""Command line: ai-glasses-stop {demo,conform,status,pause,resume,stop,lift,consent,verify-log}"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from stop_authority import verify

from .controller import GlassesStopController, load_config
from .demo import run_demo, run_interactive

DEFAULT_STATE_DIR = ".glasses_stop"


def _controller(a) -> GlassesStopController:
    cfg = load_config(a.state_dir)
    agent = a.agent or cfg.get("agent_id") or "glasses-assistant"
    saved_owner = cfg.get("stop_owner")
    if a.owner and saved_owner and a.owner != saved_owner:
        raise SystemExit(f"this state folder already names '{saved_owner}' as the stop owner; "
                         "--owner cannot change it")
    owner = saved_owner or a.owner
    if not owner:
        raise SystemExit('name the stop owner once with --owner "Full Name" (a named person, not a team)')
    kwargs = {}
    if cfg.get("capture_actions"):
        kwargs["capture_actions"] = cfg["capture_actions"]
    return GlassesStopController(agent, stop_owner=owner, allow=["show_cue", "capture_photo"],
                                 state_dir=a.state_dir, **kwargs)


def _common(p) -> None:
    p.add_argument("--state-dir", default=DEFAULT_STATE_DIR, help="folder for state, consent and the audit log")
    p.add_argument("--agent", default=None, help="agent id (default: the one saved in the state folder)")
    p.add_argument("--owner", default=None, help="named stop owner, set on the first command and saved in the state folder")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="ai-glasses-stop",
                                 description="Stop control, consent gating and agent action cutoff for AI glasses apps.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("demo", help="run the 30-second demo, no glasses needed")
    d.add_argument("--interactive", action="store_true", help="type commands yourself")
    d.add_argument("--adapter", default="simulator",
                   choices=["simulator", "memomind", "even-g2", "mentraos", "brilliant"],
                   help="feed the demo through an adapter stub")
    d.add_argument("--state-dir", default=None, help="folder for the demo files (default .glasses_stop_demo)")

    cf = sub.add_parser("conform", help="run the stop and consent conformance check (exit 0 only if all pass)")
    cf.add_argument("--adapter", default="mock",
                    choices=["mock", "simulator", "memomind", "even-g2", "mentraos", "brilliant", "even-hub"],
                    help="adapter to drive pause and stop events (default: mock, offline)")
    cf.add_argument("--json", action="store_true", help="print the report as JSON")
    cf.add_argument("--output", default=None, help="also write the JSON report to this file")
    cf.add_argument("--audit-log", default=None, help="copy the generated audit log to this file")
    cf.add_argument("--work-dir", default=None,
                    help="folder for the check's state and log (default: .glasses_stop_conform)")
    cf.add_argument("--simulator-url", default=None,
                    help="live Even Hub simulator automation URL for --adapter even-hub "
                         "(or set EVEN_HUB_SIMULATOR_URL)")

    s = sub.add_parser("status", help="show state, consent and whether stop-authority is stopped")
    _common(s)

    p = sub.add_parser("pause", help="anyone pauses capture")
    _common(p)
    p.add_argument("--by", required=True)
    p.add_argument("--reason", default="")

    r = sub.add_parser("resume", help="stop owner resumes capture")
    _common(r)
    r.add_argument("--by", required=True)
    r.add_argument("--reason", default="")

    st = sub.add_parser("stop", help="anyone pulls the hard stop")
    _common(st)
    st.add_argument("--by", required=True)
    st.add_argument("--reason", default="")

    li = sub.add_parser("lift", help="stop owner lifts the hard stop")
    _common(li)
    li.add_argument("--by", required=True)
    li.add_argument("--reason", default="")

    c = sub.add_parser("consent", help="grant or withdraw consent for a capture kind")
    csub = c.add_subparsers(dest="consent_cmd", required=True)
    g = csub.add_parser("grant")
    _common(g)
    g.add_argument("kind")
    g.add_argument("--by", required=True)
    g.add_argument("--purpose", default="")
    g.add_argument("--minutes", type=float, default=None)
    w = csub.add_parser("withdraw")
    _common(w)
    w.add_argument("kind")
    w.add_argument("--by", required=True)

    v = sub.add_parser("verify-log", help="check the hash chain of the audit log")
    _common(v)
    v.add_argument("path", nargs="?", default=None)
    return ap


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)

    if a.cmd == "demo":
        if a.interactive:
            return run_interactive(a.state_dir)
        return run_demo(a.adapter, a.state_dir)

    if a.cmd == "conform":
        from .conformance import ConformError, format_report, run_conformance
        try:
            report = run_conformance(a.adapter, work_dir=a.work_dir or ".glasses_stop_conform",
                                     audit_log=a.audit_log, simulator_url=a.simulator_url)
        except ConformError as exc:
            print(f"conform: {exc}", file=sys.stderr)
            return 2
        text = json.dumps(report, indent=2)
        if a.output:
            Path(a.output).write_text(text + "\n", encoding="utf-8")
        print(text if a.json else format_report(report))
        return 0 if report["all_passed"] else 1

    if a.cmd == "verify-log":
        if a.path:
            path = Path(a.path)
        else:
            g = _controller(a)
            path = g.log_path
        ok, _, msg = verify(path)
        print(msg)
        return 0 if ok else 1

    g = _controller(a)

    if a.cmd == "status":
        s = g.status()
        print(f"agent: {s['agent_id']}")
        print(f"stop owner: {s['stop_owner']}")
        print(f"state: {s['state']}")
        if not s["state_file_readable"]:
            print(f"note: {s['problem']}; treated as HARD_STOP")
        print(f"stop-authority stopped: {s['stop_authority_killed']}")
        consent = s["consent"]
        if consent.get("unreadable"):
            print("consent: unreadable; treated as no consent")
        else:
            for kind in ("camera", "microphone", "recording", "upload"):
                entry = consent.get(kind)
                if isinstance(entry, dict) and entry.get("granted") is True:
                    exp = entry.get("expires_at")
                    print(f"consent {kind}: granted" + (", with an expiry time" if exp else ""))
                else:
                    print(f"consent {kind}: not granted")
        print(f"audit log: {s['log']}")
        return 0

    if a.cmd == "pause":
        d = g.pause_capture(by=a.by, reason=a.reason)
    elif a.cmd == "resume":
        d = g.resume_capture(by=a.by, reason=a.reason)
    elif a.cmd == "stop":
        d = g.hard_stop(by=a.by, reason=a.reason)
    elif a.cmd == "lift":
        d = g.lift(by=a.by, reason=a.reason)
    elif a.cmd == "consent":
        if a.consent_cmd == "grant":
            d = g.grant_consent(a.kind, by=a.by, purpose=a.purpose, minutes=a.minutes)
        else:
            d = g.withdraw_consent(a.kind, by=a.by)
    else:
        return 1
    print(f"{d.code}: {d.reason}; state {g.state.value}")
    return 0 if d.allowed else 2


if __name__ == "__main__":
    raise SystemExit(main())
