"""Even Hub adapter: real Even Hub event schema, checked against the official simulator."""
import json
import os
import time
from pathlib import Path

import pytest

from ai_glasses_stop_authority.adapters import ADAPTERS, SDK_ADAPTERS, EvenHubAdapter
from ai_glasses_stop_authority.adapters.even_hub import parse_event
from ai_glasses_stop_authority.adapters.even_hub_simulator import EvenHubSimulatorClient
from ai_glasses_stop_authority.states import GlassesEvent, GlassesState

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "even_hub_simulator_events.json"
OWNER = "Jordan Lee"


def captured():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["events"]


def value(event):
    return None if event is None else GlassesEvent(event).value


def test_even_hub_adapter_is_separate_from_brand_stubs():
    assert "even-hub" not in ADAPTERS
    assert SDK_ADAPTERS["even-hub"] is EvenHubAdapter
    assert "even-g2" in ADAPTERS  # the notional G2 stub stays as it was


def test_even_hub_status_flags_are_honest():
    adapter = EvenHubAdapter()
    assert adapter.hardware_tested is False
    assert adapter.simulator_tested is True
    shown = adapter.show_state("HARD_STOP")
    assert shown["hardware_tested"] is False and shown["simulator_tested"] is True
    cutoff = adapter.stop_capture(["microphone"])
    assert cutoff["sent_to_hardware"] is False
    doc = __import__(EvenHubAdapter.__module__, fromlist=["x"]).__doc__
    assert "Not tested on physical glasses" in doc


@pytest.mark.parametrize("row", captured(), ids=[r["action"] for r in captured()])
def test_simulator_captured_events_map_as_documented(row):
    got = EvenHubAdapter().translate(row["event"])
    assert value(got) == row["expect"], row


def test_simulator_tap_without_event_type_is_a_click_and_ignored():
    tap = {"sysEvent": {"eventSource": 1}}
    assert parse_event(tap) == {"envelope": "sysEvent", "event_type": "CLICK", "event_source": "glasses_right"}
    assert EvenHubAdapter().translate(tap) is None


def test_long_press_from_simulator_has_no_source_and_still_pauses():
    press = {"sysEvent": {"eventType": 9}}
    assert parse_event(press)["event_source"] is None
    assert EvenHubAdapter().translate(press) == GlassesEvent.PAUSE_CAPTURE


@pytest.mark.parametrize("raw,want", [
    ({"type": "sysEvent", "jsonData": {"eventType": 9}}, "pause_capture"),
    ({"type": "sys_event", "data": {"eventType": "LONG_PRESS_EVENT"}}, "pause_capture"),
    (["sys_event", {"Event_Type": "LONG_PRESS"}], "pause_capture"),
    ({"type": "text_event", "jsonData": {"eventType": "DOUBLE_CLICK"}}, "hard_stop"),
    ({"listEvent": {"currentSelectItemIndex": 2, "eventType": 3}}, "hard_stop"),
    ({"sysEvent": {"eventType": "3", "eventSource": "TOUCH_EVENT_FROM_RING"}}, "hard_stop"),
    (json.dumps({"sysEvent": {"eventType": 9}}), "pause_capture"),
    (json.dumps({"sysEvent": {"eventType": 9}}).encode("utf-8"), "pause_capture"),
    ({"sysEvent": {"eventType": 10}}, None),
    ({"sysEvent": {"eventType": 1}}, None),
    ({"sysEvent": {"eventType": 5}}, None),
    ({"sysEvent": {"eventType": 8, "imuData": {"x": 0, "y": 0, "z": 1}}}, None),
    ({"menuItemClickEvent": {"itemID": 1}}, None),
    ({"audioEvent": {"audioPcm": [0, 1, 2]}}, None),
    ({"sysEvent": {"eventType": 99}}, None),
    ({"sysEvent": {"eventType": "NOT_A_REAL_EVENT"}}, None),
    ({"event": "touchpad_long_press"}, None),  # the notional stub name is not an Even Hub event
    ({}, None),
    (None, None),
    (42, None),
    ("not json", None),
    (b"\xff\xfe", None),
])
def test_even_hub_event_shapes(raw, want):
    assert value(EvenHubAdapter().translate(raw)) == want


def test_ring_source_is_reported():
    parsed = parse_event({"sysEvent": {"eventType": 3, "eventSource": 2}})
    assert parsed["event_source"] == "ring"


def test_gesture_map_cannot_loosen_a_stop():
    with pytest.raises(ValueError):
        EvenHubAdapter({"CLICK": "lift"})
    with pytest.raises(ValueError):
        EvenHubAdapter({"DOUBLE_CLICK": "resume_capture"})
    with pytest.raises(ValueError):
        EvenHubAdapter({"SWIPE": "hard_stop"})
    custom = EvenHubAdapter({"CLICK": "hard_stop"})
    assert custom.translate({"sysEvent": {"eventSource": 1}}) == GlassesEvent.HARD_STOP


def test_audio_frame_is_capture_data_not_a_stop():
    adapter = EvenHubAdapter()
    assert adapter.audio_frame({"audioEvent": {"audioPcm": [1, 2, 255]}}) == bytes([1, 2, 255])
    assert adapter.audio_frame({"type": "audioEvent", "jsonData": {"audioPcm": "AQI="}}) == bytes([1, 2])
    assert adapter.audio_frame({"sysEvent": {"eventType": 9}}) is None
    assert adapter.translate({"audioEvent": {"audioPcm": [1, 2, 255]}}) is None


def test_controller_applies_even_hub_events_and_owner_rule_holds(g):
    adapter = EvenHubAdapter()
    g.grant_consent("microphone", by="wearer")
    assert g.check_capture("microphone").allowed

    g.apply_adapter_event(adapter, {"sysEvent": {"eventType": 9}}, by="wearer")
    assert g.state == GlassesState.CAPTURE_PAUSED
    assert not g.check_capture("microphone").allowed
    assert g.guard_action("show_cue").allowed  # pause leaves non-capture actions running

    # No glasses gesture resumes capture.
    for raw in ({"sysEvent": {"eventSource": 1}}, {"sysEvent": {"eventType": 10}},
                {"textEvent": {"eventType": 1}}, {"textEvent": {"eventType": 2}}):
        g.apply_adapter_event(adapter, raw, by=OWNER)
    assert g.state == GlassesState.CAPTURE_PAUSED

    g.apply_adapter_event(adapter, {"sysEvent": {"eventType": 3, "eventSource": 1}}, by="anyone")
    assert g.state == GlassesState.HARD_STOP
    assert g.stop_authority.is_killed()

    # A double tap after the stop does not lift it, whoever sends it.
    g.apply_adapter_event(adapter, {"sysEvent": {"eventType": 3, "eventSource": 1}}, by=OWNER)
    assert g.state == GlassesState.HARD_STOP

    refused = g.lift(by="agent")
    assert not refused.allowed and g.state == GlassesState.HARD_STOP
    lifted = g.lift(by=OWNER)
    assert lifted.allowed and g.state != GlassesState.HARD_STOP

    ok, _, msg = g.audit.verify()
    assert ok, msg
    entries = g.audit.entries()
    assert any(e.get("event") == "adapter_event_ignored" and e.get("adapter") == "even-hub" for e in entries)


def test_simulator_client_only_allows_local_addresses():
    EvenHubSimulatorClient("http://127.0.0.1:9898")
    EvenHubSimulatorClient("http://localhost:9898")
    for bad in ("http://example.com:9898", "https://127.0.0.1:9898", "http://10.0.0.5:9898"):
        with pytest.raises(ValueError):
            EvenHubSimulatorClient(bad)
    with pytest.raises(ValueError):
        EvenHubSimulatorClient().send_input("swipe")


def test_simulator_client_reads_probe_events_from_console():
    entries = [
        {"id": 1, "message": "[EvenAppBridge] Bridge initialized"},
        {"id": 2, "message": 'PROBE_EVENT {"sysEvent":{"eventType":9},"jsonData":{"eventType":9}}'},
        {"id": 3, "message": "PROBE_EVENT not json"},
    ]
    events = EvenHubSimulatorClient.events_from_console(entries)
    assert events == [{"sysEvent": {"eventType": 9}, "jsonData": {"eventType": 9}}]


@pytest.mark.skipif(not os.environ.get("EVEN_HUB_SIMULATOR_URL"),
                    reason="set EVEN_HUB_SIMULATOR_URL to run against a live Even Hub simulator")
def test_live_even_hub_simulator_round_trip():
    client = EvenHubSimulatorClient(os.environ["EVEN_HUB_SIMULATOR_URL"])
    assert client.ping()
    adapter = EvenHubAdapter()
    expected = {"click": None, "double_click": "hard_stop", "long_press": "pause_capture",
                "long_press_release": None, "up": None, "down": None}
    for action, want in expected.items():
        before = client.console()
        since = before[-1]["id"] if before else None
        client.send_input(action)
        events = []
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not events:
            time.sleep(0.3)
            events = client.events_from_console(client.console(since))
        assert events, f"no probe event after {action}"
        assert value(adapter.translate(events[0])) == want, (action, events[0])
