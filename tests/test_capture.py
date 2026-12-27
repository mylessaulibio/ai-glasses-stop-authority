"""Spec tests 15 to 18: capture cutoff."""
from conftest import OWNER


def test_15_unknown_capture_kind_refused(g):
    g.grant_consent("location", by=OWNER)
    d = g.check_capture("location")
    assert not d.allowed
    assert d.code == "unknown_capture_kind"


def test_16_capture_refused_when_paused_even_with_consent(g):
    g.grant_consent("camera", by=OWNER)
    g.pause_capture(by="wearer")
    d = g.check_capture("camera")
    assert not d.allowed
    assert d.code == "capture_paused"


def test_17_capture_refused_in_hard_stop(g):
    g.grant_consent("camera", by=OWNER)
    g.hard_stop(by="anyone")
    d = g.check_capture("camera")
    assert not d.allowed
    assert d.code == "hard_stop"


def test_18_unreadable_consent_file_refuses_capture(g):
    g.grant_consent("camera", by=OWNER)
    assert g.check_capture("camera").allowed
    (g.state_dir / "consent.json").write_text("{not json", encoding="utf-8")
    d = g.check_capture("camera")
    assert not d.allowed
    assert d.code == "no_consent"
