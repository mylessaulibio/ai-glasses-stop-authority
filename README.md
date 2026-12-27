# ai-glasses-stop-authority

[![PyPI version](https://img.shields.io/pypi/v/ai-glasses-stop-authority.svg)](https://pypi.org/project/ai-glasses-stop-authority/)
[![CI](https://github.com/mylessaulibio/ai-glasses-stop-authority/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mylessaulibio/ai-glasses-stop-authority/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://pypi.org/project/ai-glasses-stop-authority/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/mylessaulibio/ai-glasses-stop-authority/blob/main/LICENSE)
[![GitHub release](https://img.shields.io/github/v/release/mylessaulibio/ai-glasses-stop-authority.svg)](https://github.com/mylessaulibio/ai-glasses-stop-authority/releases)

Stop control, consent gating and agent action cutoff for AI glasses apps.

The wearer pressed stop. Did the glasses stop capturing, and did the agent stop acting?

Built on [stop-authority](https://github.com/mylessaulibio/stop-authority). Works with a terminal simulator, so you do not need glasses to try it.

## Try it in 30 seconds

```bash
pip install ai-glasses-stop-authority
ai-glasses-stop demo
```

`pip install ai-glasses-stop-authority` also installs `stop-authority` 0.2.4 or later (below 0.3). The source is on [GitHub](https://github.com/mylessaulibio/ai-glasses-stop-authority).

Output from a real run:

```
AI glasses stop-authority demo (no glasses needed)

 1. start                        state ACTIVE
 2. consent granted for camera   by wearer
 3. capture photo                ALLOWED  capture_allowed
 4. agent shows cue card         ALLOWED  allowed
 5. wearer pauses capture        state CAPTURE_PAUSED
 6. capture photo                REFUSED  capture_paused
 7. agent shows cue card         ALLOWED  allowed
 8. anyone pulls hard stop       state HARD_STOP
 9. agent shows cue card         REFUSED  stopped
10. capture photo                REFUSED  hard_stop
11. agent tries to lift stop     REFUSED  only the stop owner can lift
12. stop owner lifts stop        state CAPTURE_PAUSED (capture stays paused)
13. audit log                    chain intact,  entries: 14

Demo passed. Next: ai-glasses-stop verify-log .glasses_stop_demo/glasses-assistant.log.jsonl
Brake Drill self-check: https://killswitch.aihabits.ai/
```

You will see capture allowed, the wearer pause capture, anyone pull a hard stop, the agent's next action refused, a lift attempt by the agent refused, and the audit log checked.

Anyone can pause capture or pull the hard stop. Only the named stop owner can resume or lift it.

Want to drive it yourself? Run `ai-glasses-stop demo --interactive`. To send the same demo through a brand adapter stub, add `--adapter memomind`, `--adapter even-g2`, `--adapter mentraos` or `--adapter brilliant`.

**Not ready to install?** Take the free, private [Brake Drill self-check](https://killswitch.aihabits.ai/?utm_source=github&utm_medium=readme&utm_campaign=ai-glasses-stop-authority). Ten questions, about 60 seconds, no email needed.

> **Beta, not certified.** It controls only what is routed through it. Nothing here is tested on physical glasses; the Even Hub adapter is checked against the official simulator only. See [DISCLAIMER.md](DISCLAIMER.md).

## The three states

| State | Capture (camera, microphone, recording, upload) | Other agent actions, such as cue cards |
|---|---|---|
| `ACTIVE` | Allowed only with consent on record that has not expired | Checked by stop-authority |
| `CAPTURE_PAUSED` | Refused | Checked by stop-authority |
| `HARD_STOP` | Refused | Refused by stop-authority with code `stopped` |

- Anyone can pause capture or pull the hard stop.
- Only the named stop owner can resume capture or lift the hard stop.
- A pause is handled by the glasses layer. It does not pull the stop-authority stop, so cue cards and other non-capture actions keep working while capture is paused.
- If the state file is missing, unreadable or holds an unknown value, the glasses are treated as `HARD_STOP`.
- When the stop owner lifts a hard stop, the glasses go back to the state they were in before the stop. If capture was paused before the stop, it stays paused.

## Quickstart code

Save this as `quickstart.py` and run `python quickstart.py`, or run `python examples/quickstart.py`:

```python
from ai_glasses_stop_authority import GlassesStopController

glasses = GlassesStopController("glasses-assistant", stop_owner="Jordan Lee",
                                allow=["show_cue", "capture_photo"])
glasses.grant_consent("camera", by="Jordan Lee", purpose="meeting notes")

print("capture before pause:", glasses.check_capture("camera").allowed)
glasses.pause_capture(by="wearer", reason="temple button")
print("capture after pause: ", glasses.check_capture("camera").allowed)
print("cue card after pause:", glasses.guard_action("show_cue").allowed)
glasses.hard_stop(by="anyone", reason="stop drill")
print("cue card after stop: ", glasses.guard_action("show_cue").allowed)
```

Output:

```
capture before pause: True
capture after pause:  False
cue card after pause: True
cue card after stop:  False
```

## Consent

Capture needs consent on record for that kind: `camera`, `microphone`, `recording` or `upload`. Consent can have an expiry time, and it can be withdrawn. A withdrawal takes effect on the next check.

```python
glasses.grant_consent("microphone", by="Jordan Lee", purpose="meeting notes", minutes=30)
glasses.check_capture("microphone")     # allowed while consent is valid
glasses.withdraw_consent("microphone", by="Jordan Lee")
glasses.check_capture("microphone")     # refused with code no_consent
```

The consent file holds only the kind, who granted it, the purpose and the times. It never holds audio, images or transcripts.

## Agent actions

Every agent action goes through `guard_action()`, which hands it to the stop-authority guard. The allowlist, approvals, cost cap and the rule "no record, no action" all stay in stop-authority.

```python
glasses.guard_action("show_cue")        # allowed in ACTIVE and in CAPTURE_PAUSED
glasses.guard_action("capture_photo")   # refused in CAPTURE_PAUSED with code capture_paused
glasses.hard_stop(by="anyone")
glasses.guard_action("show_cue")        # refused with code stopped
```

By default these action names count as capture and are refused while capture is paused: `capture_photo`, `start_recording`, `record_audio`, `upload_media`. Pass `capture_actions=[...]` to change the list.

If a pause or a hard stop arrives while an approval is pending, the yes is not returned.

The stop-authority guard is available as `glasses.stop_authority` for advanced use, such as a cost cap or a post-stop audit.

## Command line

Name the stop owner once, on the first command. It is saved in the state folder.

```bash
ai-glasses-stop consent grant camera --by "Jordan Lee" --owner "Jordan Lee" --minutes 30
ai-glasses-stop status
ai-glasses-stop pause --by wearer --reason "temple button"
ai-glasses-stop resume --by "Jordan Lee"
ai-glasses-stop stop --by anyone --reason "stop drill"
ai-glasses-stop lift --by "Jordan Lee"
ai-glasses-stop consent withdraw camera --by "Jordan Lee"
ai-glasses-stop verify-log
```

| Command | What it does |
|---|---|
| `ai-glasses-stop demo [--interactive] [--adapter NAME]` | Runs the demo, no glasses needed |
| `ai-glasses-stop conform [--adapter NAME] [--json] [--output PATH] [--audit-log PATH]` | Runs the six stop and consent conformance scenarios. Exit 0 only if all pass |
| `ai-glasses-stop status` | Shows the state, consent for each kind, and whether stop-authority is stopped |
| `ai-glasses-stop pause --by NAME` | Anyone pauses capture |
| `ai-glasses-stop resume --by NAME` | The stop owner resumes capture |
| `ai-glasses-stop stop --by NAME` | Anyone pulls the hard stop |
| `ai-glasses-stop lift --by NAME` | The stop owner lifts the hard stop |
| `ai-glasses-stop consent grant KIND --by NAME [--minutes N]` | Grants consent |
| `ai-glasses-stop consent withdraw KIND --by NAME` | Withdraws consent |
| `ai-glasses-stop verify-log [PATH]` | Checks the hash chain |

A refused command exits with status 2. You can also run `python -m ai_glasses_stop_authority`.

## Adapters

| Adapter | Status |
|---|---|
| Terminal simulator | Works, no glasses needed |
| MemoMind | Stub, not tested on hardware |
| Even Realities G2 | Stub, not tested on hardware |
| MentraOS | Stub, not tested on hardware |
| Brilliant Labs | Stub, not tested on hardware |
| Even Hub (Even Realities G2) | Reads the real Even Hub event schema. Checked against the official Even Hub simulator. Not tested on physical glasses |

Each brand stub maps notional input event names to `pause_capture`, `resume_capture`, `hard_stop` or `lift`. Confirm those names against the brand SDK before you rely on them. An unknown event is ignored and logged, never guessed. A stub's `stop_capture()` only records the cutoff request. It does not switch off any hardware.

### Even Hub adapter

The Even Hub adapter reads the event objects that an Even Hub app receives from Even Realities G2 glasses, as defined by `@evenrealities/even_hub_sdk` 0.0.16. The event shapes were checked against `@evenrealities/evenhub-simulator` 0.9.5.

An Even Hub app is JavaScript inside the Even Realities phone app. The Python adapter does not connect to the glasses. The app forwards each event, for example as JSON, and Python applies it:

```python
from ai_glasses_stop_authority import GlassesStopController
from ai_glasses_stop_authority.adapters import EvenHubAdapter

g = GlassesStopController("glasses-assistant", stop_owner="Jordan Lee", state_dir=".glasses_stop")
adapter = EvenHubAdapter()

# Event forwarded by the Even Hub app after a long press on the glasses.
g.apply_adapter_event(adapter, {"sysEvent": {"eventType": 9}}, by="wearer")
print(g.state.value)
```

Default gesture mapping, a proposal and not an Even Realities standard:

| Even Hub event | Result |
|---|---|
| Long press starts (`eventType` 9) | Pause capture |
| Double tap (`eventType` 3) | Hard stop |
| Single tap, long press release, scroll, menu, audio frames | Ignored and logged |

No glasses gesture resumes capture or lifts a stop. Only the named stop owner can do that, from the app or the phone. A single tap can arrive with no `eventType`, because the value 0 is dropped on the wire. The adapter treats that as a tap and ignores it.

To repeat the simulator check, start the simulator with `--automation-port 9898` and a probe app that logs each `bridge.onEvenHubEvent` event as `PROBE_EVENT <json>`. Then run `EVEN_HUB_SIMULATOR_URL=http://127.0.0.1:9898 python -m pytest -rs`. The simulator is a development tool, not a replacement for hardware testing.

## Conformance check

`ai-glasses-stop conform` runs six scripted stop and consent scenarios against one adapter and prints a pass/fail report. B2B teams can drop it into CI. It exits with 0 only when all six scenarios pass and the audit log chain is intact. Otherwise it exits non-zero.

```bash
ai-glasses-stop conform
ai-glasses-stop conform --adapter even-g2 --json --output conform-report.json --audit-log conform-audit.jsonl
```

Output from a real run:

```
AI glasses stop and consent conformance check
adapter: mock (offline mock)
events: scripted adapter events
simulator tested: no   hardware tested: no   live simulator: no

1. pause_blocks_capture                PASS  pause event set CAPTURE_PAUSED; camera capture and capture_photo refused with capture_paused
2. hard_stop_blocks_all                PASS  stop event set HARD_STOP; capture and tool actions refused until the stop owner lifted it
3. consent_expiry_blocks_capture       PASS  consent with a 1 second time limit expired; later camera capture refused with consent_expired
4. consent_withdrawal_blocks_capture   PASS  consent withdrawn mid-session; the next camera capture was refused with no_consent
5. reload_preserves_stop_state         PASS  new controller on the same state folder kept CAPTURE_PAUSED and HARD_STOP after reload
6. fail_closed_on_fault                PASS  malformed, missing and unreadable consent, a bridge error and a missing state file all refused capture, and each refusal or error was written to the audit log

audit log: chain intact,  entries: 52  (.glasses_stop_conform/state/glasses-conform.log.jsonl)

Conformance passed: 6/6 scenarios passed
```

| Scenario | What must happen |
|---|---|
| `pause_blocks_capture` | After a pause event from the adapter, camera capture and the `capture_photo` action are refused with `capture_paused` |
| `hard_stop_blocks_all` | After a stop event from the adapter, capture and tool actions are refused. A lift by anyone other than the stop owner is refused. Capture works again only after the stop owner lifts the stop |
| `consent_expiry_blocks_capture` | Consent with a short time limit expires, and later capture is refused with `consent_expired` |
| `consent_withdrawal_blocks_capture` | Consent is withdrawn mid-session, and the next capture is refused with `no_consent` |
| `reload_preserves_stop_state` | A new controller on the same state folder, standing in for app backgrounding or restart, keeps `CAPTURE_PAUSED` and `HARD_STOP` and never resets to allow |
| `fail_closed_on_fault` | Malformed, missing or unreadable consent, a bridge error from an adapter, and a missing state file all refuse capture, and each refusal or error is written to the audit log |

| Option | What it does |
|---|---|
| `--adapter NAME` | `mock` (default, offline), `simulator`, `memomind`, `even-g2`, `mentraos`, `brilliant` or `even-hub` |
| `--json` | Prints the report as JSON |
| `--output PATH` | Also writes the JSON report to a file |
| `--audit-log PATH` | Copies the generated audit log to a file |
| `--work-dir PATH` | Folder for the check's state and log (default `.glasses_stop_conform`) |
| `--simulator-url URL` | Live Even Hub simulator automation URL for `--adapter even-hub`. `EVEN_HUB_SIMULATOR_URL` works too |

The JSON report lists passed and total, each scenario with pass/fail and a reason, adapter details including `simulator_tested`, `hardware_tested` and `live_simulator`, and the result of checking the audit log with the `stop-authority` verifier.

Pause and stop are sent as the adapter's own input events, so the adapter's event mapping is part of the check. With `--adapter even-hub` and no simulator URL, the check uses Even Hub events recorded from the official simulator. With a simulator URL, it sends a long press and a double tap to the live simulator and uses the events the probe app reports. The check tests the gate in this package as driven through the adapter. It does not test physical glasses.

## Audit log

Glasses events and stop-authority decisions, stops, lifts and refused lifts go into one hash-chained log: `.glasses_stop/glasses-assistant.log.jsonl`. Each entry carries the hash of the entry before it. If a line is edited, deleted or reordered, the check points at the first broken line.

```bash
ai-glasses-stop verify-log .glasses_stop/glasses-assistant.log.jsonl
stop-authority verify-log .glasses_stop/glasses-assistant.log.jsonl
```

Both commands check the same chain. Payloads are stored only as a SHA-256 hash. A sample log from the demo is in [examples/notional-session.jsonl](examples/notional-session.jsonl).

There is a notional company policy example in [examples/enterprise_policy.py](examples/enterprise_policy.py): meetings start with capture paused, and only the meeting owner resumes it.

There is a B2B field inspection example in [examples/field_inspection_checklist.py](examples/field_inspection_checklist.py). Run `python examples/field_inspection_checklist.py`. A notional inspector works through a hands-free checklist: safety gear check, panel serial capture, torque and seal verification, and final sign-off. Every photo and every pass/fail sign-off needs an explicit confirmation first. Mid-job, the wearer pauses capture and a bystander withdraws consent. Both refuse capture and are logged, and the job goes on only after an explicit confirmation by the named stop owner. The example writes a hash-chained job record to `.glasses_stop_inspection/` and checks it with the `stop-authority` verifier.

## Limits

- It controls only what is routed through it. A vendor's own firmware, a separate phone app or a cloud service that never calls the gate is outside its reach.
- Adapter stubs are not tested on physical glasses. The Even Hub adapter is checked against the official simulator only, not on physical glasses.
- It is beta, not certified. It is not legal or compliance advice, and it does not make an app compliant with any recording or consent law.

See [DISCLAIMER.md](DISCLAIMER.md).

## License

MIT License. Copyright Myles Saulibio, 2026.
