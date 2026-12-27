"""MentraOS adapter stub. Not tested on hardware.

Maps notional MentraOS button events and the voice phrase "stop" to glasses
stop events. Public OS: https://github.com/Mentra-Community/MentraOS

"""
from __future__ import annotations

from .base import StubAdapter


class MentraOSAdapter(StubAdapter):
    name = "mentraos"
    hardware_tested = False  # not tested on hardware

    # Notional event names. Confirm them against the brand SDK before claiming support.
    event_map = {
        ("event", "button_press"): "pause_capture",
        ("event", "button_double_press"): "resume_capture",
        ("event", "button_long_press"): "hard_stop",
        ("phrase", "stop"): "hard_stop",
        ("phrase", "pause capture"): "pause_capture",
        ("command", "lift"): "lift",
    }
