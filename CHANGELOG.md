# Changelog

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
