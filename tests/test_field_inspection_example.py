"""B2B field inspection checklist worked example."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "field_inspection_checklist.py"


def run(tmp_path):
    return subprocess.run([sys.executable, str(EXAMPLE), str(tmp_path / "job")], cwd=tmp_path,
                          capture_output=True, text=True, encoding="utf-8")


def test_example_runs_clean_and_chain_is_intact(tmp_path):
    r = run(tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Inspection example passed" in r.stdout
    assert "chain intact" in r.stdout
    assert "notional" in r.stdout.lower()


def test_example_gates_and_interruptions(tmp_path):
    out = run(tmp_path).stdout
    import re

    def refused(label, code):
        return re.search(re.escape(label) + r"\s+REFUSED\s+" + code, out) is not None

    assert refused("sign-off, no confirm", "confirmation_missing")
    assert refused("photo, no confirm", "confirmation_missing")
    assert refused("photo while paused", "capture_paused")
    assert refused("agent tries to resume", "resume_refused")
    assert "REFUSED  no_consent" in out
    for step in ("safety gear check", "panel serial capture", "torque and seal verification", "final sign-off"):
        assert step in out


def test_job_record_contents_and_chain(tmp_path):
    run(tmp_path)
    log = tmp_path / "job" / "field-inspection.log.jsonl"
    entries = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    events = [e.get("event") for e in entries]
    assert events.count("confirmation_missing") == 2
    assert events.count("inspection_sign_off") == 3
    assert events.count("inspection_photo_captured") == 2
    assert "consent_withdrawn" in events and "resume_refused" in events
    assert "inspection_completed" in events
    assert any(e.get("site_id") == "NOTIONAL-SITE-07" for e in entries)
    r = subprocess.run(["stop-authority", "verify-log", str(log)], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0 and "chain intact" in r.stdout
    # Tampering with one line breaks the chain.
    lines = log.read_text(encoding="utf-8").splitlines()
    lines[3] = lines[3].replace("confirmation_missing", "inspection_sign_off")
    log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    r = subprocess.run(["stop-authority", "verify-log", str(log)], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode != 0
