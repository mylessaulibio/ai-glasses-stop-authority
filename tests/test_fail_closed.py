"""Spec tests 31 to 33: fail closed."""
import json

from ai_glasses_stop_authority.adapters import SimulatorAdapter

from conftest import OWNER, events


def test_31_unreadable_or_unknown_state_file_is_hard_stop(make):
    a = make("a")
    a.grant_consent("camera", by=OWNER)
    (a.state_dir / "glasses-state.json").write_text("{not json", encoding="utf-8")
    assert a.state.value == "HARD_STOP"
    assert not a.check_capture("camera").allowed
    d = a.guard_action("show_cue")
    assert not d.allowed and d.code == "state_unreadable"
    assert "state_unreadable" in events(a)

    b = make("b")
    (b.state_dir / "glasses-state.json").write_text(json.dumps({"state": "PARTY_MODE"}), encoding="utf-8")
    assert b.state.value == "HARD_STOP"
    assert not b.guard_action("show_cue").allowed

    c = make("c")
    (c.state_dir / "glasses-state.json").unlink()
    assert c.state.value == "HARD_STOP"


def test_32_unreadable_kill_file_is_hard_stop(g):
    g.grant_consent("camera", by=OWNER)
    g.stop_authority.kill_file.write_text("{not json", encoding="utf-8")
    assert g.state.value == "HARD_STOP"
    cap = g.check_capture("camera")
    assert not cap.allowed and cap.code == "hard_stop"
    d = g.guard_action("show_cue")
    assert not d.allowed and d.code == "stopped"


class BrokenAdapter(SimulatorAdapter):
    name = "broken"

    def translate(self, raw_event):
        raise RuntimeError("adapter crashed")


def test_33_adapter_error_is_ignored_and_logged(g):
    g.pause_capture(by="wearer")
    result = g.apply_adapter_event(BrokenAdapter(), "resume", by=OWNER)
    assert result is None
    assert g.state.value == "CAPTURE_PAUSED"
    assert "adapter_error" in events(g)

    g2_result = g.apply_adapter_event(SimulatorAdapter(), "lift", by=OWNER)
    assert g2_result is None or not g2_result.allowed or g.state.value == "CAPTURE_PAUSED"
