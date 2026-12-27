"""Small client for the official Even Hub simulator automation API.

The Even Hub simulator (`@evenrealities/evenhub-simulator`, checked against
0.9.5) can open a local HTTP automation server when started with
`--automation-port`. This client uses only the Python standard library to:

* check the simulator is up (`GET /api/ping`),
* send a touchpad action (`POST /api/input`),
* read the app's console output (`GET /api/console`),
* pull Even Hub events that a probe app printed to its console.

It only connects to the local machine (127.0.0.1, localhost or ::1). It is a
development and test helper. It is not needed at runtime and does not prove
anything about physical glasses.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Optional
from urllib.parse import urlparse

ACTIONS = ("up", "down", "click", "double_click", "long_press", "long_press_release", "context_menu")
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
EVENT_PREFIX = "PROBE_EVENT "


class SimulatorError(RuntimeError):
    pass


class EvenHubSimulatorClient:
    def __init__(self, base_url: str = "http://127.0.0.1:9898", timeout: float = 5.0) -> None:
        parsed = urlparse(base_url)
        if parsed.scheme != "http" or parsed.hostname not in LOCAL_HOSTS:
            raise ValueError("the simulator client only connects to a local http address")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _call(self, method: str, path: str, body: Optional[dict] = None) -> bytes:
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.base_url + path, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.read()
        except (urllib.error.URLError, OSError) as exc:
            raise SimulatorError(f"simulator request failed: {exc.__class__.__name__}") from exc

    def ping(self) -> bool:
        return self._call("GET", "/api/ping").decode("utf-8", "replace").strip() == "pong"

    def send_input(self, action: str) -> dict:
        if action not in ACTIONS:
            raise ValueError(f"unknown simulator action '{action}'. Choose one of: {', '.join(ACTIONS)}")
        raw = self._call("POST", "/api/input", {"action": action})
        try:
            return json.loads(raw.decode("utf-8"))
        except ValueError:
            return {"ok": False}

    def console(self, since_id: Optional[int] = None) -> list[dict]:
        path = "/api/console" if since_id is None else f"/api/console?since_id={int(since_id)}"
        data = json.loads(self._call("GET", path).decode("utf-8"))
        entries = data.get("entries", []) if isinstance(data, dict) else []
        return [e for e in entries if isinstance(e, dict)]

    @staticmethod
    def events_from_console(entries: list[dict], prefix: str = EVENT_PREFIX) -> list[Any]:
        """Even Hub events a probe app logged as '<prefix><json>'."""
        events = []
        for entry in entries:
            message = entry.get("message")
            if isinstance(message, str) and message.startswith(prefix):
                try:
                    events.append(json.loads(message[len(prefix):]))
                except ValueError:
                    continue
        return events
