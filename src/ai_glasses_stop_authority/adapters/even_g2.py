"""Even Realities G2 adapter stub. Not tested on hardware.

Maps notional G2 touchpad and ring button events to glasses stop events.
Public templates: https://github.com/even-realities/evenhub-templates

"""
from __future__ import annotations

from .base import StubAdapter


class EvenG2Adapter(StubAdapter):
    name = "even-g2"
    hardware_tested = False  # not tested on hardware

    # Notional event names. Confirm them against the brand SDK before claiming support.
    event_map = {
        ("event", "touchpad_long_press"): "pause_capture",
        ("event", "touchpad_double_tap"): "resume_capture",
        ("event", "ring_long_press"): "hard_stop",
        ("event", "ring_double_press"): "lift",
    }
