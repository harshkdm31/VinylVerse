import json

import pytest

from test_direct import BAD_LANGUAGE, GOOD
from test_clock import SHEET
from vinylverse.director.brief import SongInfo
from vinylverse.director.direct import DirectorError, direct
from vinylverse.director.llm import FakeLLM
from vinylverse.director.report import write_direction, write_failure


def test_success_writes_script_plan_and_report(tmp_path):
    d = direct(SHEET, SongInfo(title="Test"), FakeLLM([BAD_LANGUAGE, GOOD]), sandbox=False)
    report = write_direction(d, tmp_path)
    assert (tmp_path / "scene.py").read_text() == d.script
    plan = (tmp_path / "plan.md").read_text()
    assert "An image." in plan and 'Song: "Test"' in plan and "fake:model" in plan
    saved = json.loads((tmp_path / "director.json").read_text())
    assert saved == report
    assert saved["ok"] and saved["attempts"] == 2 and saved["template"] == "snow_diorama"
    assert saved["history"][0]["stage"] == "language" and "script" not in saved["history"][0]
    assert saved["input_tokens"] > 0


def test_failure_keeps_the_last_draft_for_inspection(tmp_path):
    with pytest.raises(DirectorError) as exc:
        direct(SHEET, SongInfo(), FakeLLM([BAD_LANGUAGE] * 2), max_attempts=2, sandbox=False)
    report = write_failure(exc.value, tmp_path)
    assert not report["ok"] and "after 2 attempts" in report["error"]
    assert "sparkle" in (tmp_path / "scene_rejected.py").read_text()
    assert not (tmp_path / "scene.py").exists()
