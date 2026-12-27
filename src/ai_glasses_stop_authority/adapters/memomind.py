"""MemoMind adapter stub. Not tested on hardware.

Maps notional MemoMind temple touch, button and phone plugin events to
glasses stop events. Public SDK: https://github.com/memomind-open/plugin-open-platform

"""
from __future__ import annotations

from .base import StubAdapter


class MemoMindAdapter(StubAdapter):
    name = "memomind"
    hardware_tested = False  # not tested on hardware

    # Notional event names. Confirm them against the brand SDK before claiming support.
    event_map = {
        ("event", "temple_long_press"): "pause_capture",
        ("event", "temple_tap"): "resume_capture",
        ("event", "button_stop"): "hard_stop",
        ("command", "pause"): "pause_capture",
        ("command", "resume"): "resume_capture",
        ("command", "stop"): "hard_stop",
        ("command", "lift"): "lift",
    }
