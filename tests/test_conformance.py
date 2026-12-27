"""Conformance test kit: runner, report and CLI."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ai_glasses_stop_authority import conformance
from ai_glasses_stop_authority.conformance import CONFORM_ADAPTERS, SCENARIOS, ConformError, run_conformance

ROOT = Path(__file__).resolve().parents[1]


def cli(*args, cwd):
    env = dict(os.environ)
    env.pop("EVEN_HUB_SIMULATOR_URL", None)
    return subprocess.run([sys.executable, "-m", "ai_glasses_stop_authority", "conform", *args], cwd=cwd,
                          capture_output=True, text=True, encoding="utf-8", env=env)


def test_six_named_scenarios():
    assert SCENARIOS == (
        "pause_blocks_capture",
        "hard_stop_blocks_all",
        "consent_expiry_blocks_capture",
        "consent_withdrawal_blocks_capture",
        "reload_preserves_stop_state",
        "fail_closed_on_fault",
    )


OFFLINE = [a for a in CONFORM_ADAPTERS]


@pytest.mark.parametrize("adapter", OFFLINE)
def test_all_six_pass_on_every_adapter_offline(adapter, tmp_path):
    report = run_conformance(adapter, work_dir=tmp_path / adapter)
    assert report["total"] == 6
    assert report["passed"] == 6, report["scenarios"]
    assert report["all_passed"] is True
    assert [s["scenario"] for s in report["scenarios"]] == list(SCENARIOS)
    assert all(s["passed"] and s["reason"] for s in report["scenarios"])
    meta = report["adapter"]
    assert meta["name"] == adapter
    assert meta["hardware_tested"] is False
    assert meta["simulator_tested"] is (adapter == "even-hub")
    live = adapter == "even-hub" and bool(os.environ.get("EVEN_HUB_SIMULATOR_URL"))
    assert meta["live_simulator"] is live
    audit = report["audit_log"]
    assert audit["chain_intact"] is True
    assert "chain intact" in audit["message"]
    assert audit["entries"] > 6


def test_audit_log_holds_stop_authority_and_glasses_records(tmp_path):
    report = run_conformance("mock", work_dir=tmp_path / "w")
    events = [json.loads(line).get("event") for line in
              Path(report["audit_log"]["path"]).read_text(encoding="utf-8").splitlines()]
    for needed in ("stop", "lift_refused", "lift", "capture_decision", "consent_withdrawn", "adapter_error"):
        assert needed in events, needed


def test_audit_log_copy_is_written_and_intact(tmp_path):
    target = tmp_path / "out" / "conform-audit.jsonl"
    report = run_conformance("memomind", work_dir=tmp_path / "w", audit_log=target)
    assert target.exists()
    assert report["audit_log"]["path"] == str(target)
    r = subprocess.run(["stop-authority", "verify-log", str(target)], capture_output=True, text=True,
                       encoding="utf-8")
    assert r.returncode == 0 and "chain intact" in r.stdout


def test_unknown_adapter_raises():
    with pytest.raises(ConformError):
        run_conformance("nope")


def test_simulator_url_only_for_even_hub(tmp_path):
    with pytest.raises(ConformError):
        run_conformance("mock", work_dir=tmp_path / "w", simulator_url="http://127.0.0.1:9898")


def test_unreachable_simulator_is_a_setup_error(tmp_path):
    with pytest.raises(ConformError):
        run_conformance("even-hub", work_dir=tmp_path / "w", simulator_url="http://127.0.0.1:9")


def test_a_broken_gate_fails_the_scenario_and_the_report(tmp_path, monkeypatch):
    from ai_glasses_stop_authority.controller import GlassesStopController
    from ai_glasses_stop_authority.decision import GlassesDecision

    real = GlassesStopController.check_capture

    def leaky(self, kind, payload=None, session=""):
        d = real(self, kind, payload, session)
        if d.code == "capture_paused":  # pretend a pause did not block capture
            return GlassesDecision(True, "capture_allowed", "leak", kind, d.state, d.entry_hash)
        return d

    monkeypatch.setattr(GlassesStopController, "check_capture", leaky)
    report = run_conformance("mock", work_dir=tmp_path / "w")
    assert report["all_passed"] is False
    failed = {s["scenario"] for s in report["scenarios"] if not s["passed"]}
    assert "pause_blocks_capture" in failed
    assert "reload_preserves_stop_state" in failed


def test_cli_text_output_and_exit_zero(tmp_path):
    r = cli(cwd=tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "adapter: mock (offline mock)" in r.stdout
    assert "Conformance passed: 6/6 scenarios passed" in r.stdout
    assert "chain intact" in r.stdout
    for name in SCENARIOS:
        assert name in r.stdout
    assert (tmp_path / ".glasses_stop_conform").is_dir()


def test_cli_json_output_file_and_audit_log(tmp_path):
    r = cli("--adapter", "even-g2", "--json", "--output", "report.json", "--audit-log", "audit.jsonl", cwd=tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    data = json.loads(r.stdout)
    assert data["adapter"]["name"] == "even-g2"
    assert data["passed"] == 6 and data["all_passed"] is True
    assert json.loads((tmp_path / "report.json").read_text(encoding="utf-8")) == data
    assert (tmp_path / "audit.jsonl").exists()
    assert data["audit_log"]["chain_intact"] is True


def test_cli_returns_nonzero_when_a_scenario_fails(tmp_path, monkeypatch, capsys):
    from ai_glasses_stop_authority import cli as cli_mod

    def failing(*a, **k):
        return {"tool": "ai-glasses-stop conform", "package_version": "x",
                "adapter": {"name": "mock", "kind": "offline mock", "event_source": "scripted adapter events",
                            "simulator_tested": False, "hardware_tested": False, "live_simulator": False},
                "passed": 5, "total": 6, "all_passed": False,
                "scenarios": [{"scenario": n, "passed": n != "fail_closed_on_fault",
                               "reason": "x"} for n in SCENARIOS],
                "audit_log": {"path": "p", "entries": 1, "chain_intact": True, "first_bad_line": None,
                              "message": "chain intact", "verifier": "stop-authority verify"}}

    monkeypatch.setattr(conformance, "run_conformance", failing)
    monkeypatch.chdir(tmp_path)
    assert cli_mod.main(["conform"]) == 1
    assert "Conformance FAILED: 5/6" in capsys.readouterr().out


def test_cli_broken_chain_fails(tmp_path, monkeypatch):
    """If the audit chain is broken, the run fails even when all scenarios pass."""
    real = conformance.verify

    def broken(path):
        ok, bad, msg = real(path)
        return False, 3, "chain broken at line 3"

    monkeypatch.setattr(conformance, "verify", broken)
    report = run_conformance("mock", work_dir=tmp_path / "w")
    assert report["passed"] == 6
    assert report["all_passed"] is False


def test_cli_setup_error_exits_2(tmp_path):
    r = cli("--adapter", "mock", "--simulator-url", "http://127.0.0.1:9898", cwd=tmp_path)
    assert r.returncode == 2
    r = cli("--adapter", "even-hub", "--simulator-url", "http://127.0.0.1:9", cwd=tmp_path)
    assert r.returncode == 2
    assert "not reachable" in r.stderr


def test_help_lists_conform():
    r = subprocess.run([sys.executable, "-m", "ai_glasses_stop_authority", "--help"],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0 and "conform" in r.stdout


@pytest.mark.skipif(not os.environ.get("EVEN_HUB_SIMULATOR_URL"),
                    reason="set EVEN_HUB_SIMULATOR_URL to run against a live Even Hub simulator")
def test_live_even_hub_simulator_conformance(tmp_path):
    report = run_conformance("even-hub", work_dir=tmp_path / "live",
                             simulator_url=os.environ["EVEN_HUB_SIMULATOR_URL"])
    assert report["adapter"]["live_simulator"] is True
    assert report["adapter"]["event_source"] == "live Even Hub simulator"
    assert report["passed"] == 6, report["scenarios"]
    assert report["audit_log"]["chain_intact"] is True
    assert report["all_passed"] is True
