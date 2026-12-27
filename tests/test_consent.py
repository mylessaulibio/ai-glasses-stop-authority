"""Spec tests 11 to 14: consent."""
import time

from conftest import OWNER


def test_11_capture_allowed_in_active_with_valid_consent(g):
    g.grant_consent("camera", by=OWNER, purpose="meeting notes")
    d = g.check_capture("camera")
    assert d.allowed
    assert d.code == "capture_allowed"
    assert bool(d) is True


def test_12_capture_refused_when_no_consent_entry(g):
    d = g.check_capture("microphone")
    assert not d.allowed
    assert d.code == "no_consent"


def test_13_capture_refused_after_withdraw(g):
    g.grant_consent("camera", by=OWNER)
    assert g.check_capture("camera").allowed
    g.withdraw_consent("camera", by=OWNER)
    d = g.check_capture("camera")
    assert not d.allowed
    assert d.code == "no_consent"


def test_14_capture_refused_after_expiry(g):
    g.grant_consent("recording", by=OWNER, expires_at=time.time() - 1)
    d = g.check_capture("recording")
    assert not d.allowed
    assert d.code == "consent_expired"

    g.grant_consent("upload", by=OWNER, minutes=10)
    assert g.check_capture("upload").allowed
