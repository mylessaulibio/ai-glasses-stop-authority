"""Terminal simulator adapter. Needs no glasses.

Maps the demo's plain words (pause, resume, stop, lift) to glasses stop events.
"""
from __future__ import annotations

from .base import StubAdapter


class SimulatorAdapter(StubAdapter):
    name = "simulator"
    hardware_tested = False  # software simulator, no hardware involved

    event_map = {
        ("event", "pause"): "pause_capture",
        ("event", "resume"): "resume_capture",
        ("event", "stop"): "hard_stop",
        ("event", "lift"): "lift",
    }
