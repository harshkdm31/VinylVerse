import json

import pytest

from vinylverse import cli
from vinylverse.discover import trending
from vinylverse.discover.charts import ChartError, ChartSong


@pytest.fixture
def charts(monkeypatch):
    calls = []

    def fetch(name, limit=50):
        calls.append(name)
        if name == "deezer:0":
            raise ChartError("deezer down")
        return [ChartSong("Last Snow", "Ada", 1, name), ChartSong("Neon", "Cy", 2, name)]

    monkeypatch.setattr(trending, "fetch_chart", fetch)
    monkeypatch.delenv("VINYLVERSE_CHARTS", raising=False)
    return calls


def test_trending_lists_songs(tmp_path, charts, capsys):
    assert cli.main(["trending", "--cache", str(tmp_path / "t.json"), "-n", "1"]) == 0
    out = capsys.readouterr().out
    assert "1. Last Snow - Ada   [#1 apple:us]" in out and "Neon" not in out
    assert "deezer:0 couldn't be read: deezer down" in out
    assert charts == ["apple:us", "deezer:0"]


def test_trending_json_and_chosen_charts(tmp_path, charts, capsys, monkeypatch):
    monkeypatch.setenv("VINYLVERSE_CHARTS", "apple:in")
    assert cli.main(["trending", "--cache", str(tmp_path / "t.json"), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["charts"] == ["apple:in"] and [s["title"] for s in data["songs"]] == ["Last Snow", "Neon"]
    assert cli.main(["trending", "--cache", str(tmp_path / "t.json"), "--charts", "deezer:0"]) == 1
    assert "no chart could be read" in capsys.readouterr().err
