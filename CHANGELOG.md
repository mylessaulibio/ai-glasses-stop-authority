# Changelog

## 0.2.0 (December 27, 2026)

- New `ai-glasses-stop conform` conformance check. It runs six stop and consent scenarios: pause blocks capture, hard stop blocks all, consent expiry, consent withdrawal, reload keeps stop state, and fail closed on fault. Works with `mock`, the terminal simulator, the four brand stubs, or `even-hub`. Prints a pass/fail report with adapter details and the audit log check, and exits 0 only when all six pass and the chain is intact. Supports `--json`, `--output`, `--audit-log`, `--work-dir` and `--simulator-url` for a live Even Hub simulator.
- New B2B field inspection checklist example, `examples/field_inspection_checklist.py`, with confirmation gates before photos and sign-offs, a wearer pause and a bystander consent withdrawal mid-job, and a hash-chained job record.

## 0.1.1 (December 27, 2026)

- CI now tests Ubuntu, macOS and Windows on Python 3.10, 3.11 and 3.12, with `fail-fast: false`.
- File reads and writes in the package and tests now name UTF-8 explicitly, and the README quickstart test accepts Windows line endings.
- New Even Hub adapter (`even-hub`) that reads the real Even Hub event schema from `@evenrealities/even_hub_sdk` 0.0.16. Checked against the official Even Hub simulator 0.9.5. Not tested on physical glasses.
- New local client for the Even Hub simulator automation API, used by an optional live simulator test.
- The existing brand stubs, including the notional Even Realities G2 stub, are unchanged.

## 0.1.0 (December 27, 2026)

First local build.

- Three-state machine: `ACTIVE`, `CAPTURE_PAUSED`, `HARD_STOP`. Anyone can pause capture or pull the hard stop. Only the named stop owner can resume or lift.
- A capture pause is handled in the glasses layer, so non-capture agent actions keep working. `stop-authority` `kill()` is called only for a hard stop.
- Consent gate for camera, microphone, recording and upload, with expiry and withdrawal.
- Agent action gate wired to `stop-authority` 0.2.4.
- One shared hash-chained audit log, checked by `ai-glasses-stop verify-log` or `stop-authority verify-log`.
- `ai-glasses-stop demo`, a terminal demo that needs no glasses.
- Adapter stubs for MemoMind, Even Realities G2, MentraOS and Brilliant Labs, not tested on hardware.

Beta, not certified. It controls only what is routed through it.
