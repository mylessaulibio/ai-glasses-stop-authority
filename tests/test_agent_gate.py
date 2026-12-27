"""Spec tests 19 to 25: agent action gate."""
from conftest import OWNER


def test_19_allowed_action_passes_in_active(g):
    d = g.guard_action("show_cue")
    assert d.allowed
    assert d.code == "allowed"
    assert d.upstream is not None and d.upstream.code == "allowed"


def test_20_action_not_on_allowlist_refused(g):
    d = g.guard_action("upload_photo")
    assert not d.allowed
    assert d.code == "not_allowed"


def test_21_approval_denied_refused(make):
    g = make(require_approval=["save_note"], approver=lambda a, p, s: False)
    d = g.guard_action("save_note")
    assert not d.allowed
    assert d.code == "approval_denied"


def test_22_pause_blocks_capture_action_but_not_cue_and_never_kills(g):
    g.pause_capture(by="wearer")
    d = g.guard_action("capture_photo")
    assert not d.allowed
    assert d.code == "capture_paused"
    cue = g.guard_action("show_cue")
    assert cue.allowed and cue.code == "allowed"
    assert g.stop_authority.is_killed() is False
    assert not g.stop_authority.kill_file.exists() or "\"killed\": true" not in g.stop_authority.kill_file.read_text(encoding="utf-8")


def test_23_hard_stop_refuses_every_action_as_stopped(g):
    g.hard_stop(by="anyone")
    for action in ("show_cue", "save_note", "capture_photo"):
        d = g.guard_action(action)
        assert not d.allowed
        assert d.code == "stopped"


def test_24_pause_or_stop_during_pending_approval_wins(make):
    holder = {}

    def approver_pauses(action, payload, session):
        holder["g"].pause_capture(by="wearer", reason="paused while approval pending")
        return True

    a = make("a", require_approval=["save_note"], approver=approver_pauses)
    holder["g"] = a
    d = a.guard_action("save_note")
    assert not d.allowed
    assert d.code == "capture_paused"

    def approver_stops(action, payload, session):
        holder["g"].hard_stop(by="anyone", reason="stopped while approval pending")
        return True

    b = make("b", require_approval=["save_note"], approver=approver_stops)
    holder["g"] = b
    d = b.guard_action("save_note")
    assert not d.allowed
    assert d.code in ("stopped", "hard_stop")


def test_25_cost_cap_passed_through(make):
    g = make(cost_cap=1.0)
    d = g.guard_action("show_cue")
    assert not d.allowed
    assert d.code == "cost_missing"
    ok = g.guard_action("show_cue", worst_case_cost=0.25)
    assert ok.allowed
