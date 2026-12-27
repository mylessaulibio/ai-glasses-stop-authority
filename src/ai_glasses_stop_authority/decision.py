"""Decision returned by the glasses controller."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional


@dataclass(frozen=True)
class GlassesDecision:
    """Result of a capture check, an agent action check, or a state change.

    `allowed` is True only for a clear yes. `code` says why.
    `upstream` holds the stop-authority Decision when one was made.
    """

    allowed: bool
    code: str
    reason: str
    kind_or_action: str
    state: str
    entry_hash: Optional[str] = None
    upstream: Optional[Any] = None

    def __bool__(self) -> bool:  # lets you write `if glasses.check_capture("camera"):`
        return self.allowed
