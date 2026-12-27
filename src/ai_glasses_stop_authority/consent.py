"""Consent records for capture kinds.

consent.json holds one entry per capture kind: who granted it, the purpose,
when, and when it expires. It never holds media, transcripts or names of
bystanders. A missing or unreadable consent file means no consent.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Optional

from .states import atomic_write_json

CAPTURE_KINDS = ("camera", "microphone", "recording", "upload")


class ConsentStore:
    def __init__(self, path: str | os.PathLike):
        self.path = Path(path)

    def _load(self) -> tuple[Optional[dict], str]:
        if not self.path.exists():
            return {}, ""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("consent file is not an object")
            return data, ""
        except Exception as exc:
            return None, f"consent file unreadable: {exc.__class__.__name__}"

    def snapshot(self) -> dict:
        data, problem = self._load()
        if data is None:
            return {"unreadable": True, "problem": problem}
        return data

    def check(self, kind: str, now: Optional[float] = None) -> tuple[bool, str, str]:
        """Return (ok, code, reason) for one capture kind."""
        now = time.time() if now is None else now
        data, problem = self._load()
        if data is None:
            return False, "no_consent", problem
        entry = data.get(kind)
        if not isinstance(entry, dict) or entry.get("granted") is not True:
            return False, "no_consent", f"no consent on record for {kind}"
        expires = entry.get("expires_at")
        if expires is not None:
            try:
                expires = float(expires)
            except (TypeError, ValueError):
                return False, "no_consent", f"consent expiry for {kind} is not readable"
            if now >= expires:
                return False, "consent_expired", f"consent for {kind} has expired"
        return True, "consent_ok", f"consent on record for {kind}"

    def grant(self, kind: str, by: str, purpose: str = "", expires_at: Optional[float] = None) -> dict:
        data, _ = self._load()
        if data is None:
            data = {}  # unreadable file: start a new record rather than trust it
        entry = {
            "granted": True,
            "granted_by": by,
            "purpose": purpose,
            "granted_at": time.time(),
            "expires_at": expires_at,
        }
        data[kind] = entry
        atomic_write_json(self.path, data)
        return entry

    def withdraw(self, kind: str, by: str) -> dict:
        data, _ = self._load()
        if data is None:
            data = {}
        entry = {"granted": False, "withdrawn_by": by, "withdrawn_at": time.time()}
        data[kind] = entry
        atomic_write_json(self.path, data)
        return entry
