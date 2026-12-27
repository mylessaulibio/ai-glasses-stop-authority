"""Spec tests 26 to 30: shared audit log."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from stop_authority import verify

from conftest import OWNER


def _busy(g):
    g.grant_consent("camera", by=OWNER)
    g.check_capture("camera", payload={"note": "first"})
    g.guard_action("show_cue")
    g.pause_capture(by="wearer")
    g.hard_stop(by="anyone")
    g.lift(by="agent")
    g.lift(by=OWNER)


def test_26_glasses_and_stop_authority_events_share_one_chain(g):
    _busy(g)
    kinds = {e["event"] for e in g.audit.entries()}
    assert {"glasses_state_change", "consent_granted", "capture_decision"} <= kinds
    assert {"decision", "stop", "lift_refused", "lift"} <= kinds
    ok, line, msg = verify(g.log_path)
    assert ok, msg
    assert g.log_path.name == "glasses-assistant.log.jsonl"


def test_27_edit_delete_or_reorder_breaks_chain_and_names_line(make):
    for name, change in (("edit", "edit"), ("delete", "delete"), ("reorder", "reorder")):
        g = make(name)
        _busy(g)
        lines = g.log_path.read_text(encoding="utf-8").splitlines()
        assert len(lines) >= 5
        if change == "edit":
            entry = json.loads(lines[2])
            entry["reason"] = "changed after the fact"
            lines[2] = json.dumps(entry, sort_keys=True)
        elif change == "delete":
            del lines[2]
        else:
            lines[2], lines[3] = lines[3], lines[2]
        g.log_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        ok, line, msg = verify(g.log_path)
        assert not ok, change
        assert line is not None and line >= 3, (change, line, msg)


def _script(name):
    found = shutil.which(name)
    if found:
        return found
    folder = Path(sys.executable).parent
    # On Windows the console script is name.exe, and in a venv it sits in Scripts.
    for candidate in (folder / name, folder / (name + ".exe"), folder / "Scripts" / (name + ".exe")):
        if candidate.exists():
            return str(candidate)
    return str(folder / name)


def test_28_both_verify_commands_agree(g, tmp_path):
    _busy(g)
    ours = subprocess.run([_script("ai-glasses-stop"), "verify-log", str(g.log_path)],
                          capture_output=True, text=True, encoding="utf-8")
    theirs = subprocess.run([_script("stop-authority"), "verify-log", str(g.log_path)],
                            capture_output=True, text=True, encoding="utf-8")
    assert ours.returncode == 0 and theirs.returncode == 0
    assert ours.stdout.strip() == theirs.stdout.strip() == "chain intact"

    lines = g.log_path.read_text(encoding="utf-8").splitlines()
    del lines[1]
    g.log_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    ours = subprocess.run([_script("ai-glasses-stop"), "verify-log", str(g.log_path)],
                          capture_output=True, text=True, encoding="utf-8")
    theirs = subprocess.run([_script("stop-authority"), "verify-log", str(g.log_path)],
                            capture_output=True, text=True, encoding="utf-8")
    assert ours.returncode != 0 and theirs.returncode != 0
    assert ours.stdout.strip() == theirs.stdout.strip()


def test_29_payload_stored_only_as_hash(g):
    secret = "PAYLOAD-TEXT-THAT-MUST-NOT-BE-STORED"
    g.grant_consent("camera", by=OWNER)
    g.check_capture("camera", payload={"transcript": secret})
    g.guard_action("show_cue", payload={"transcript": secret})
    text = g.log_path.read_text(encoding="utf-8")
    assert secret not in text
    capture = [e for e in g.audit.entries() if e["event"] == "capture_decision"][-1]
    assert len(capture["payload_sha256"]) == 64


def test_30_read_only_log_folder_refuses_capture_and_actions(g):
    if os.name != "posix":
        pytest.skip("needs POSIX file permissions")
    g.grant_consent("camera", by=OWNER)
    assert g.check_capture("camera").allowed
    folder = g.state_dir
    log = g.log_path
    lock = log.with_name(log.name + ".lock")
    modes = {p: p.stat().st_mode for p in (folder, log, lock) if p.exists()}
    try:
        for p in (log, lock):
            if p.exists():
                os.chmod(p, 0o444)
        os.chmod(folder, 0o555)
        cap = g.check_capture("camera")
        act = g.guard_action("show_cue")
    finally:
        for p, m in modes.items():
            os.chmod(p, m)
    assert not cap.allowed and cap.code == "log_error"
    assert not act.allowed and act.code == "log_error"
