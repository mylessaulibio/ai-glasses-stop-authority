"""Spec tests 37 to 40: demo and CLI."""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_37_demo_passes_quickly_without_network(tmp_path):
    env = dict(os.environ)
    # Point network access at a closed local port so any network call fails.
    env.update({"http_proxy": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9",
                "HTTP_PROXY": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9"})
    start = time.monotonic()
    r = subprocess.run([sys.executable, "-m", "ai_glasses_stop_authority", "demo"], cwd=tmp_path,
                       capture_output=True, text=True, encoding="utf-8", env=env)
    elapsed = time.monotonic() - start
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Demo passed" in r.stdout
    assert elapsed < 5, elapsed
    assert (tmp_path / ".glasses_stop_demo" / "glasses-assistant.log.jsonl").exists()


def test_38_demo_fails_when_an_expected_result_changes(tmp_path):
    env = dict(os.environ, AI_GLASSES_DEMO_FAULT="cue_after_pause")
    r = subprocess.run([sys.executable, "-m", "ai_glasses_stop_authority", "demo"], cwd=tmp_path,
                       capture_output=True, text=True, encoding="utf-8", env=env)
    assert r.returncode != 0
    assert "Demo failed" in r.stdout
    assert "Demo passed" not in r.stdout


def test_39_module_help_works():
    r = subprocess.run([sys.executable, "-m", "ai_glasses_stop_authority", "--help"],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0
    assert "demo" in r.stdout and "verify-log" in r.stdout


def test_40_readme_quickstart_runs_and_prints_expected_lines(tmp_path):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```python\r?\n(.*?)\r?\n```", readme, flags=re.S)
    assert blocks, "README has no python block"
    snippet = blocks[0]
    script = tmp_path / "quickstart.py"
    script.write_text(snippet, encoding="utf-8")
    r = subprocess.run([sys.executable, str(script)], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == [
        "capture before pause: True",
        "capture after pause:  False",
        "cue card after pause: True",
        "cue card after stop:  False",
    ]
    other = tmp_path / "example"
    other.mkdir()
    example = subprocess.run([sys.executable, str(ROOT / "examples" / "quickstart.py")], cwd=other,
                             capture_output=True, text=True, encoding="utf-8")
    assert example.returncode == 0, example.stderr
    assert example.stdout == r.stdout
