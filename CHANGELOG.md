# Changelog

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
