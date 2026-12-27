"""Append-only audit log shared with stop-authority.

Glasses events go into the same hash-chained JSON Lines file that
stop-authority writes (<state_dir>/<agent_id>.log.jsonl), so one chain holds
both, and `stop-authority verify-log` checks all of it. There is no update
or delete function.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

from stop_authority import EvidenceLog, verify
from stop_authority.log import payload_digest


class AuditLog:
    def __init__(self, path: str | os.PathLike):
        self.path = Path(path)
        self.log = EvidenceLog(self.path)

    def append(self, event: dict, payload: Any = None) -> Optional[dict]:
        """Add one entry. Returns None if the log could not be written."""
        body = dict(event)
        if payload is not None:
            body["payload_sha256"] = payload_digest(payload)
        try:
            return self.log.append(body)
        except Exception:
            return None

    def entries(self) -> list[dict]:
        try:
            return self.log.entries()
        except Exception:
            return []

    def verify(self) -> tuple[bool, Optional[int], str]:
        return verify(self.path)
