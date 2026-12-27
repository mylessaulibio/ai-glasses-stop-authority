"""Common adapter interface for glasses brands.

An adapter turns a brand's raw input event into one GlassesEvent:
pause_capture, resume_capture, hard_stop or lift. Unknown events return None
and are never guessed.
"""
from __future__ import annotations

from typing import Any, Iterable, Optional, Protocol, runtime_checkable

from ..states import GlassesEvent


@runtime_checkable
class GlassesAdapter(Protocol):
    name: str
    hardware_tested: bool

    def translate(self, raw_event: Any) -> Optional[GlassesEvent]: ...
    def show_state(self, state: str) -> dict: ...
    def stop_capture(self, kinds: Iterable[str]) -> dict: ...


STATE_TEXT = {
    "ACTIVE": "Capture on",
    "CAPTURE_PAUSED": "Capture paused",
    "HARD_STOP": "Stopped",
}


class StubAdapter:
    """Base for brand stubs. Not tested on hardware.

    `stop_capture()` only records the cutoff request in memory. It does not
    switch off any hardware. Sending the cutoff to a real device is left to
    the integrator.
    """

    name = "stub"
    hardware_tested = False
    event_map: dict = {}

    def __init__(self) -> None:
        self.cutoff_requests: list[list[str]] = []

    @staticmethod
    def _key(raw_event: Any) -> Optional[tuple]:
        if isinstance(raw_event, str):
            return ("event", raw_event)
        if isinstance(raw_event, dict):
            for field in ("event", "type", "command", "phrase"):
                value = raw_event.get(field)
                if isinstance(value, str):
                    return (field, value.strip().lower())
        return None

    def translate(self, raw_event: Any) -> Optional[GlassesEvent]:
        key = self._key(raw_event)
        if key is None:
            return None
        mapped = self.event_map.get(key)
        return GlassesEvent(mapped) if mapped else None

    def show_state(self, state: str) -> dict:
        state = str(getattr(state, "value", state))
        return {"adapter": self.name, "state": state, "text": STATE_TEXT.get(state, "Stopped"),
                "hardware_tested": self.hardware_tested}

    def stop_capture(self, kinds: Iterable[str]) -> dict:
        kinds = list(kinds)
        self.cutoff_requests.append(kinds)
        return {"adapter": self.name, "cutoff_requested": kinds, "sent_to_hardware": False,
                "note": "stub only: not tested on hardware"}
