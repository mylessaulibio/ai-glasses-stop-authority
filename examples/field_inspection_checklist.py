"""B2B field inspection and QA checklist, worked example.

A notional industrial inspection on AI glasses. The inspector walks a
multi-step checklist hands free. Every photo capture and every pass/fail
sign-off needs an explicit confirmation from the inspector first. A wearer
pause and a bystander consent withdrawal in the middle of the job refuse
capture, are logged, and the job continues only after an explicit
confirmation by the named stop owner.

All site, asset and job IDs are notional. The run is scripted, so the
confirmations below stand in for the inspector's tap or voice confirmation.

Run: python examples/field_inspection_checklist.py
"""
from __future__ import annotations

import sys
import shutil
from pathlib import Path

from ai_glasses_stop_authority import GlassesStopController

AGENT_ID = "field-inspection"
STOP_OWNER = "Riley Chen"  # notional site supervisor and named stop owner
INSPECTOR = "inspector"
JOB = {
    "job_id": "NOTIONAL-JOB-2041",
    "site_id": "NOTIONAL-SITE-07",
    "asset_id": "NOTIONAL-ASSET-PANEL-3B",
}

# step name, kind of step, result recorded by the inspector
CHECKLIST = [
    ("safety gear check", "sign_off", "pass"),
    ("panel serial capture", "photo", "captured"),
    ("torque and seal verification", "sign_off", "pass"),
    ("final sign-off", "sign_off", "pass"),
]


class Inspection:
    def __init__(self, glasses: GlassesStopController, out=sys.stdout):
        self.g = glasses
        self.out = out
        self.n = 0
        self.failures: list[str] = []

    def line(self, label: str, value: str) -> None:
        self.n += 1
        print(f"{self.n:>2}. {label:<40} {value}", file=self.out)

    def expect(self, what: str, got, want) -> None:
        if got != want:
            self.failures.append(f"{what}: expected {want}, got {got}")

    def log(self, event: str, **fields) -> None:
        body = {"event": event, "agent_id": AGENT_ID, "stop_owner": STOP_OWNER, "state": self.g.state.value}
        body.update(JOB)
        body.update(fields)
        if self.g.audit.append(body) is None:
            self.failures.append(f"could not write {event} to the job record")

    # ------------------------------------------------------- gated steps
    def photo(self, step: str, confirmed: bool):
        """Photo capture. Refused unless the inspector explicitly confirms."""
        if not confirmed:
            self.log("confirmation_missing", step=step, action="capture_photo", allowed=False,
                     by=INSPECTOR, reason="no explicit confirmation before photo capture")
            return False, "confirmation_missing"
        d = self.g.check_capture("camera", payload={"step": step, **JOB}, session=JOB["job_id"])
        if d.allowed:
            self.log("inspection_photo_captured", step=step, by=INSPECTOR, allowed=True)
        return d.allowed, d.code

    def sign_off(self, step: str, result: str, confirmed: bool):
        """Pass/fail sign-off. Refused unless the inspector explicitly confirms."""
        if not confirmed:
            self.log("confirmation_missing", step=step, action="sign_off", allowed=False,
                     by=INSPECTOR, reason="no explicit confirmation before sign-off")
            return False, "confirmation_missing"
        # A sign-off is a job record, not a capture, but it is still refused under a hard stop.
        if self.g.state.value == "HARD_STOP":
            self.log("inspection_sign_off_refused", step=step, by=INSPECTOR, allowed=False,
                     reason="hard stop is on")
            return False, "hard_stop"
        self.log("inspection_sign_off", step=step, result=result, by=INSPECTOR, allowed=True,
                 confirmed=True)
        return True, "signed_off"


def run(state_dir: Path, out=sys.stdout) -> int:
    g = GlassesStopController(AGENT_ID, stop_owner=STOP_OWNER, allow=["show_cue"], state_dir=state_dir)
    job = Inspection(g, out)
    print("B2B field inspection checklist (notional site, asset and job IDs)", file=out)
    print(f"job {JOB['job_id']}  site {JOB['site_id']}  asset {JOB['asset_id']}", file=out)
    print(f"stop owner: {STOP_OWNER}", file=out)
    print(file=out)
    job.log("inspection_started", by=INSPECTOR)

    # Consent for the inspection photos, given for this job only.
    g.grant_consent("camera", by=STOP_OWNER, purpose="notional panel inspection photos", minutes=60)
    job.line("camera consent for this job", "granted by " + STOP_OWNER)

    # Step 1: safety gear check, sign-off. First try has no confirmation.
    step, _, result = CHECKLIST[0]
    ok, code = job.sign_off(step, result, confirmed=False)
    job.line(f"{step}: sign-off, no confirm", f"REFUSED  {code}")
    job.expect("sign-off without confirmation", (ok, code), (False, "confirmation_missing"))
    ok, code = job.sign_off(step, result, confirmed=True)
    job.line(f"{step}: inspector confirms", f"SIGNED   {result}")
    job.expect("sign-off with confirmation", ok, True)

    # Step 2: panel serial capture, with a wearer pause in the middle.
    step = CHECKLIST[1][0]
    ok, code = job.photo(step, confirmed=False)
    job.line(f"{step}: photo, no confirm", f"REFUSED  {code}")
    job.expect("photo without confirmation", (ok, code), (False, "confirmation_missing"))

    g.pause_capture(by=INSPECTOR, reason="wearer paused: colleague walking through the panel area")
    job.line("wearer pauses capture", f"state {g.state.value}")
    ok, code = job.photo(step, confirmed=True)
    job.line(f"{step}: photo while paused", f"REFUSED  {code}")
    job.expect("photo while paused", (ok, code), (False, "capture_paused"))

    d = g.resume_capture(by="agent", reason="agent tries to resume")
    job.line("agent tries to resume", f"REFUSED  {d.code}")
    job.expect("resume by agent", d.allowed, False)

    d = g.resume_capture(by=STOP_OWNER, reason="inspector confirmed the area is clear")
    job.line("stop owner confirms and resumes", f"state {g.state.value}")
    job.expect("resume by stop owner", (d.allowed, g.state.value), (True, "ACTIVE"))

    ok, code = job.photo(step, confirmed=True)
    job.line(f"{step}: inspector confirms", "CAPTURED" if ok else f"REFUSED  {code}")
    job.expect("photo after confirmed resume", ok, True)

    # Bystander withdraws consent before the torque and seal check.
    g.withdraw_consent("camera", by="bystander", reason="bystander withdrew consent")
    job.line("bystander withdraws consent", "camera consent withdrawn")
    ok, code = job.photo("torque and seal photo", confirmed=True)
    job.line("torque and seal photo", f"REFUSED  {code}")
    job.expect("photo after consent withdrawal", (ok, code), (False, "no_consent"))

    # Consent comes back only after an explicit confirmation, recorded by the stop owner.
    job.log("consent_reconfirm_requested", by=INSPECTOR, reason="ask the bystander to confirm again")
    g.grant_consent("camera", by=STOP_OWNER, purpose="bystander confirmed consent again", minutes=60)
    job.line("bystander confirms consent again", "granted by " + STOP_OWNER)
    ok, code = job.photo("torque and seal photo", confirmed=True)
    job.line("torque and seal photo", "CAPTURED" if ok else f"REFUSED  {code}")
    job.expect("photo after consent confirmed again", ok, True)

    # Step 3 and step 4: sign-offs with explicit confirmation.
    for step, _, result in CHECKLIST[2:]:
        ok, code = job.sign_off(step, result, confirmed=True)
        job.line(f"{step}: inspector confirms", f"SIGNED   {result}" if ok else f"REFUSED  {code}")
        job.expect(f"{step} sign-off", ok, True)

    job.log("inspection_completed", by=INSPECTOR)
    job.line("inspection completed", "job record closed")

    ok, _, msg = g.audit.verify()
    entries = len(g.audit.entries())
    job.line("job record", f"{msg},  entries: {entries}")
    job.expect("job record chain", ok, True)
    print(file=out)
    if job.failures:
        print("Inspection example failed:", file=out)
        for f in job.failures:
            print(f"  {f}", file=out)
        return 1
    print(f"Inspection example passed. Job record: {g.log_path}", file=out)
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    folder = Path(argv[0]) if argv else Path(".glasses_stop_inspection")
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    return run(folder)


if __name__ == "__main__":
    raise SystemExit(main())
