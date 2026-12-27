"""Spec tests 1 to 10: state machine."""
from stop_authority import StopAuthority

from conftest import OWNER, events


def test_01_fresh_start_creates_active_and_logs_it(g):
    assert g.state.value == "ACTIVE"
    assert (g.state_dir / "glasses-state.json").exists()
    first = g.audit.entries()[0]
    assert first["event"] == "glasses_state_change"
    assert first["state"] == "ACTIVE"


def test_02_pause_from_active_gives_capture_paused(g):
    d = g.pause_capture(by="wearer", reason="temple button")
    assert d.allowed
    assert g.state.value == "CAPTURE_PAUSED"


def test_03_resume_by_stop_owner_returns_to_active(g):
    g.pause_capture(by="wearer")
    d = g.resume_capture(by=OWNER)
    assert d.allowed
    assert g.state.value == "ACTIVE"


def test_04_resume_by_anyone_else_is_refused_and_logged(g):
    g.pause_capture(by="wearer")
    d = g.resume_capture(by="agent")
    assert not d.allowed
    assert d.code == "resume_refused"
    assert g.state.value == "CAPTURE_PAUSED"
    assert "resume_refused" in events(g)


def test_05_hard_stop_from_active_and_from_paused(make):
    a = make("a")
    a.hard_stop(by="anyone", reason="stop drill")
    assert a.state.value == "HARD_STOP"
    assert a.stop_authority.is_killed()

    b = make("b")
    b.pause_capture(by="wearer")
    b.hard_stop(by="anyone", reason="stop drill")
    assert b.state.value == "HARD_STOP"
    assert b.stop_authority.is_killed()


def test_06_lift_by_owner_restores_state_before_stop(make):
    a = make("a")
    a.hard_stop(by="anyone")
    d = a.lift(by=OWNER)
    assert d.allowed
    assert a.state.value == "ACTIVE"
    assert not a.stop_authority.is_killed()

    b = make("b")
    b.pause_capture(by="wearer")
    b.hard_stop(by="anyone")
    d = b.lift(by=OWNER)
    assert d.allowed
    assert b.state.value == "CAPTURE_PAUSED"


def test_07_lift_by_anyone_else_is_refused_and_logged(g):
    g.hard_stop(by="anyone")
    d = g.lift(by="agent")
    assert not d.allowed
    assert d.code == "lift_refused"
    assert g.state.value == "HARD_STOP"
    assert g.stop_authority.is_killed()
    assert "lift_refused" in events(g)


def test_08_repeated_hard_stop_stays_stopped_and_logs(g):
    g.hard_stop(by="anyone")
    g.hard_stop(by="someone else")
    assert g.state.value == "HARD_STOP"
    assert "hard_stop_repeated" in events(g)


def test_09_restart_preserves_state(make):
    a = make("a")
    a.pause_capture(by="wearer")
    again = make("a")
    assert again.state.value == "CAPTURE_PAUSED"

    again.hard_stop(by="anyone")
    third = make("a")
    assert third.state.value == "HARD_STOP"


def test_10_kill_file_from_another_instance_means_hard_stop(g):
    other = StopAuthority("glasses-assistant", stop_owner=OWNER, state_dir=g.state_dir)
    other.kill(by="enterprise console", reason="remote stop")
    assert g.state.value == "HARD_STOP"
    assert not g.check_capture("camera").allowed
    d = g.guard_action("show_cue")
    assert not d.allowed and d.code == "stopped"
