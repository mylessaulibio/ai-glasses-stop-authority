"""Brilliant Labs adapter stub. Not tested on hardware.

Maps notional Brilliant Labs button and tap events to glasses stop events.
Public SDK: https://github.com/brilliantlabsAR/brilliant_sdk

"""
from __future__ import annotations

from .base import StubAdapter


class BrilliantLabsAdapter(StubAdapter):
    name = "brilliant"
    hardware_tested = False  # not tested on hardware

    # Notional event names. Confirm them against the brand SDK before claiming support.
    event_map = {
        ("event", "button_press"): "pause_capture",
        ("event", "button_double_press"): "resume_capture",
        ("event", "button_long_press"): "hard_stop",
        ("event", "tap_triple"): "lift",
    }
