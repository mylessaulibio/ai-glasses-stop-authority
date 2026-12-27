import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ai_glasses_stop_authority import GlassesStopController  # noqa: E402

OWNER = "Jordan Lee"


@pytest.fixture
def make(tmp_path):
    def _make(name="s", **kw):
        kw.setdefault("allow", ["show_cue", "save_note", "capture_photo", "start_recording"])
        return GlassesStopController("glasses-assistant", stop_owner=OWNER, state_dir=tmp_path / name, **kw)
    return _make


@pytest.fixture
def g(make):
    return make()


def events(ctrl):
    return [e.get("event") for e in ctrl.audit.entries()]
