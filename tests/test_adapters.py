"""Spec tests 34 to 36: adapter stubs."""
import pytest

from ai_glasses_stop_authority.adapters import (
    BrilliantLabsAdapter,
    EvenG2Adapter,
    MemoMindAdapter,
    MentraOSAdapter,
)
from ai_glasses_stop_authority.states import GlassesEvent

BRANDS = [MemoMindAdapter, EvenG2Adapter, MentraOSAdapter, BrilliantLabsAdapter]

EXPECTED = {
    "memomind": [({"event": "temple_long_press"}, "pause_capture"), ({"event": "temple_tap"}, "resume_capture"),
                 ({"command": "stop"}, "hard_stop"), ({"command": "lift"}, "lift")],
    "even-g2": [({"event": "touchpad_long_press"}, "pause_capture"),
                ({"event": "touchpad_double_tap"}, "resume_capture"),
                ({"event": "ring_long_press"}, "hard_stop"), ({"event": "ring_double_press"}, "lift")],
    "mentraos": [({"event": "button_press"}, "pause_capture"), ({"event": "button_double_press"}, "resume_capture"),
                 ({"phrase": "stop"}, "hard_stop"), ({"command": "lift"}, "lift")],
    "brilliant": [({"event": "button_press"}, "pause_capture"), ({"event": "button_double_press"}, "resume_capture"),
                  ({"event": "button_long_press"}, "hard_stop"), ({"event": "tap_triple"}, "lift")],
}


def test_34_brand_stubs_map_documented_events():
    for cls in BRANDS:
        adapter = cls()
        for raw, want in EXPECTED[adapter.name]:
            got = adapter.translate(raw)
            assert got == GlassesEvent(want), (adapter.name, raw, got)


def test_35_unknown_raw_event_returns_none():
    for cls in BRANDS:
        adapter = cls()
        assert adapter.translate({"event": "something_else"}) is None
        assert adapter.translate({}) is None
        assert adapter.translate(None) is None
        assert adapter.translate(42) is None


def test_36_brand_stubs_are_not_hardware_tested():
    for cls in BRANDS:
        adapter = cls()
        assert adapter.hardware_tested is False
        assert "Not tested on hardware" in (cls.__module__ and __import__(cls.__module__, fromlist=["x"]).__doc__)
        shown = adapter.show_state("HARD_STOP")
        assert shown["hardware_tested"] is False
        cutoff = adapter.stop_capture(["camera"])
        assert cutoff["sent_to_hardware"] is False
