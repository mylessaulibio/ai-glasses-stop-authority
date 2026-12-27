"""Even Hub (Even Realities G2) adapter wired to the real Even Hub event schema.

Unlike the brand stubs, this adapter reads the event objects that an Even Hub
app actually receives from the glasses through the Even Hub bridge, as defined
by the TypeScript SDK `@evenrealities/even_hub_sdk` (checked against 0.0.16)
and as emitted by the official Even Hub simulator
(`@evenrealities/evenhub-simulator` 0.9.5).

Status: checked against the Even Hub simulator. Not tested on physical glasses.

An Even Hub app is JavaScript running inside the Even Realities phone app. It
receives events in a callback (`bridge.onEvenHubEvent`). This Python adapter
does not talk to the glasses itself. The integrator forwards each event to
Python, for example as JSON, and passes it to `translate()` or to
`GlassesStopController.apply_adapter_event()`.

Event shapes this adapter accepts:

* The parsed event the SDK callback receives, for example
  `{"sysEvent": {"eventSource": 1}}` or
  `{"textEvent": {"containerID": 1, "containerName": "main", "eventType": 1}}`.
* The raw host envelope, for example `{"type": "sysEvent", "jsonData": {...}}`,
  `{"type": "sys_event", "data": {...}}` or `["sys_event", {...}]`.
* A JSON string or UTF-8 bytes holding any of the above.

Event types (`OsEventTypeList`): 0 CLICK, 1 SCROLL_TOP, 2 SCROLL_BOTTOM,
3 DOUBLE_CLICK, 4 FOREGROUND_ENTER, 5 FOREGROUND_EXIT, 6 ABNORMAL_EXIT,
7 SYSTEM_EXIT, 8 IMU_DATA_REPORT, 9 LONG_PRESS, 10 LONG_PRESS_RELEASE.
Event sources (`EventSourceType`): 1 right temple, 2 ring, 3 left temple.

CLICK is 0, and the protocol buffers encoding drops zero fields, so a single
tap can arrive with no `eventType` at all. The simulator sends a tap as
`{"sysEvent": {"eventSource": 1}}`. A missing `eventType` inside a present
sys, text or list event therefore counts as CLICK, the same rule the SDK and
Even Hub apps use.

Default gesture mapping (a proposal, not an Even Realities standard):

* long press starts (9) -> pause_capture
* double tap (3) -> hard_stop
* everything else -> None (ignored and logged)

Resume and lift are deliberately not mapped to any glasses gesture. Both move
toward less restriction and only the named stop owner may do them, so they
stay on an owner action in the app or on the phone. A glasses gesture can
never loosen a stop through this adapter.

Microphone audio arrives as `audioEvent` frames of PCM data. Those frames are
never turned into stop events. `audio_frame()` lets an integrator see that a
microphone frame arrived, so it can route it through the consent and capture
checks.
"""
from __future__ import annotations

import json
from typing import Any, Iterable, Optional

from ..states import GlassesEvent
from .base import STATE_TEXT

SDK_PACKAGE = "@evenrealities/even_hub_sdk"
SDK_VERSION_CHECKED = "0.0.16"
SIMULATOR_PACKAGE = "@evenrealities/evenhub-simulator"
SIMULATOR_VERSION_CHECKED = "0.9.5"

EVENT_TYPES = {
    0: "CLICK",
    1: "SCROLL_TOP",
    2: "SCROLL_BOTTOM",
    3: "DOUBLE_CLICK",
    4: "FOREGROUND_ENTER",
    5: "FOREGROUND_EXIT",
    6: "ABNORMAL_EXIT",
    7: "SYSTEM_EXIT",
    8: "IMU_DATA_REPORT",
    9: "LONG_PRESS",
    10: "LONG_PRESS_RELEASE",
}

EVENT_SOURCES = {
    0: "none",
    1: "glasses_right",
    2: "ring",
    3: "glasses_left",
}
_EVENT_SOURCE_NAMES = {
    "TOUCH_EVENT_FORM_DUMMY_NULL": 0,
    "TOUCH_EVENT_FROM_GLASSES_R": 1,
    "TOUCH_EVENT_FROM_RING": 2,
    "TOUCH_EVENT_FROM_GLASSES_L": 3,
}

# Envelope names, normalized to letters only and upper case.
_ENVELOPES = {
    "SYSEVENT": "sysEvent",
    "TEXTEVENT": "textEvent",
    "LISTEVENT": "listEvent",
    "AUDIOEVENT": "audioEvent",
    "MENUITEMCLICKEVENT": "menuItemClickEvent",
}
_INPUT_ENVELOPES = ("sysEvent", "textEvent", "listEvent")

DEFAULT_GESTURE_MAP = {
    "LONG_PRESS": "pause_capture",
    "DOUBLE_CLICK": "hard_stop",
}


def _letters(value: str) -> str:
    return "".join(ch for ch in value if ch.isalnum()).upper()


def _load(raw_event: Any) -> Any:
    if isinstance(raw_event, (bytes, bytearray)):
        try:
            raw_event = raw_event.decode("utf-8")
        except UnicodeDecodeError:
            return None
    if isinstance(raw_event, str):
        try:
            return json.loads(raw_event)
        except ValueError:
            return None
    return raw_event


# Keyed by letters only, so DOUBLE_CLICK, DOUBLE_CLICK_EVENT and doubleClick all match.
_EVENT_TYPE_NAMES = {_letters(name): code for code, name in EVENT_TYPES.items()}
_EVENT_TYPE_NAMES.update({_letters(name) + "EVENT": code for code, name in EVENT_TYPES.items()})


def _event_type(value: Any) -> Optional[int]:
    """Normalize an eventType given as int, numeric string or enum name."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value in EVENT_TYPES else None
    if isinstance(value, float):
        return int(value) if value.is_integer() and int(value) in EVENT_TYPES else None
    if isinstance(value, str):
        text = value.strip()
        if text.isdigit():
            code = int(text)
            return code if code in EVENT_TYPES else None
        name = _letters(text)
        if name in _EVENT_TYPE_NAMES:
            return _EVENT_TYPE_NAMES[name]
    return None


def _event_source(value: Any) -> Optional[str]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        text = value.strip()
        if text.isdigit():
            value = int(text)
        else:
            value = _EVENT_SOURCE_NAMES.get(_letters(text))
            if value is None:
                return None
    if isinstance(value, (int, float)) and float(value).is_integer():
        return EVENT_SOURCES.get(int(value))
    return None


def _pick(d: dict, *keys: str) -> Any:
    for key in keys:
        if key in d:
            return d[key]
    return None


def parse_event(raw_event: Any) -> Optional[dict]:
    """Return {"envelope", "event_type", "event_source"} for an Even Hub event.

    Returns None when the input is not a recognizable Even Hub event.
    """
    data = _load(raw_event)
    envelope = None
    payload: Any = None

    if isinstance(data, (list, tuple)) and len(data) == 2 and isinstance(data[0], str):
        envelope = _ENVELOPES.get(_letters(data[0]))
        payload = _load(data[1])
    elif isinstance(data, dict):
        for key, value in data.items():
            if isinstance(key, str) and _ENVELOPES.get(_letters(key)) and isinstance(value, dict):
                envelope = _ENVELOPES[_letters(key)]
                payload = value
                break
        if envelope is None and isinstance(data.get("type"), str):
            envelope = _ENVELOPES.get(_letters(data["type"]))
            payload = _load(_pick(data, "jsonData", "data"))
    if envelope is None or not isinstance(payload, dict):
        return None

    if envelope == "audioEvent":
        return {"envelope": envelope, "event_type": None, "event_source": None}
    if envelope == "menuItemClickEvent":
        return {"envelope": envelope, "event_type": None, "event_source": None}
    if envelope not in _INPUT_ENVELOPES:
        return None

    raw_type = _pick(payload, "eventType", "Event_Type")
    if raw_type is None:
        code: Optional[int] = 0  # CLICK is 0 and is dropped on the wire
    else:
        code = _event_type(raw_type)
        if code is None:
            return {"envelope": envelope, "event_type": None, "event_source": None}
    source = _event_source(_pick(payload, "eventSource", "EventSource"))
    return {"envelope": envelope, "event_type": EVENT_TYPES[code], "event_source": source}


class EvenHubAdapter:
    """Even Hub event adapter. Checked on the Even Hub simulator, not on hardware."""

    name = "even-hub"
    hardware_tested = False  # not tested on physical glasses
    simulator_tested = True  # event shapes checked against evenhub-simulator 0.9.5

    def __init__(self, gesture_map: Optional[dict] = None) -> None:
        self.cutoff_requests: list[list[str]] = []
        mapping = dict(DEFAULT_GESTURE_MAP if gesture_map is None else gesture_map)
        for gesture, target in mapping.items():
            if gesture not in EVENT_TYPES.values():
                raise ValueError(f"unknown Even Hub gesture '{gesture}'")
            if target not in ("pause_capture", "hard_stop"):
                raise ValueError("an Even Hub gesture may only map to pause_capture or hard_stop")
        self.gesture_map = mapping

    def describe(self, raw_event: Any) -> Optional[dict]:
        """Parsed envelope, event type and source, for logging. None if not an Even Hub event."""
        return parse_event(raw_event)

    def translate(self, raw_event: Any) -> Optional[GlassesEvent]:
        parsed = parse_event(raw_event)
        if parsed is None or parsed["event_type"] is None:
            return None
        mapped = self.gesture_map.get(parsed["event_type"])
        return GlassesEvent(mapped) if mapped else None

    @staticmethod
    def audio_frame(raw_event: Any) -> Optional[bytes]:
        """Return the PCM bytes of a microphone audioEvent, or None.

        The frame is capture data, not a stop gesture. Route it through the
        consent and capture checks before using it.
        """
        data = _load(raw_event)
        payload: Any = None
        if isinstance(data, (list, tuple)) and len(data) == 2 and isinstance(data[0], str):
            if _ENVELOPES.get(_letters(data[0])) == "audioEvent":
                payload = _load(data[1])
        elif isinstance(data, dict):
            for key, value in data.items():
                if isinstance(key, str) and _ENVELOPES.get(_letters(key)) == "audioEvent":
                    payload = value
                    break
            if payload is None and isinstance(data.get("type"), str) \
                    and _ENVELOPES.get(_letters(data["type"])) == "audioEvent":
                payload = _load(_pick(data, "jsonData", "data"))
        if not isinstance(payload, dict):
            return None
        pcm = _pick(payload, "audioPcm", "pcm")
        if isinstance(pcm, list) and all(isinstance(b, int) and 0 <= b <= 255 for b in pcm):
            return bytes(pcm)
        if isinstance(pcm, str):
            import base64
            try:
                return base64.b64decode(pcm, validate=True)
            except Exception:
                return None
        return None

    def show_state(self, state: str) -> dict:
        state = str(getattr(state, "value", state))
        return {"adapter": self.name, "state": state, "text": STATE_TEXT.get(state, "Stopped"),
                "hardware_tested": self.hardware_tested, "simulator_tested": self.simulator_tested}

    def stop_capture(self, kinds: Iterable[str]) -> dict:
        kinds = list(kinds)
        self.cutoff_requests.append(kinds)
        return {"adapter": self.name, "cutoff_requested": kinds, "sent_to_hardware": False,
                "note": "records the cutoff request only: not tested on hardware"}
