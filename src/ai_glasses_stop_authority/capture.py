"""Capture kinds and the default agent actions that count as capture."""
from __future__ import annotations

from .consent import CAPTURE_KINDS

# Agent action names refused while capture is paused. Configurable per controller.
DEFAULT_CAPTURE_ACTIONS = ("capture_photo", "start_recording", "record_audio", "upload_media")

__all__ = ["CAPTURE_KINDS", "DEFAULT_CAPTURE_ACTIONS"]
