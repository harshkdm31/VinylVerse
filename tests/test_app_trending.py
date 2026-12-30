import pytest
from fastapi.testclient import TestClient

from test_app_api import RecordingQueue
from vinylverse.app.api import Settings, create_app
from vinylverse.discover import trending
from vinylverse.discover.charts import ChartError, ChartSong


@pytest.fixture
def calls(monkeypatch):
    seen = []

    def fetch(name, limit=50):
        seen.append(name)
        return [ChartSong(f"Song {i}", "Ada", i, name) for i in range(1, 31)]

    monkeypatch.setattr(trending, "fetch_chart", fetch)
    return seen


def client(tmp_path, charts=("apple:us",)):
    return TestClient(create_app(Settings(data_dir=tmp_path, charts=charts), queue=RecordingQueue()))


def test_trending_endpoint_is_cached(tmp_path, calls):
    c = client(tmp_path)
    data = c.get("/trending?limit=5").json()
    assert data["charts"] == ["apple:us"] and len(data["songs"]) == 5 and data["songs"][0]["title"] == "Song 1"
    c.get("/trending")
    assert calls == ["apple:us"]
    c.get("/trending?refresh=true")
    c.get("/trending?refresh=true")  # a second forced refresh within 10 minutes uses the cache
    assert calls == ["apple:us", "apple:us"]
    assert (tmp_path / "trending.json").exists()


def test_trending_when_charts_are_down(tmp_path, monkeypatch):
    def down(name, limit=50):
        raise ChartError("unreachable")

    monkeypatch.setattr(trending, "fetch_chart", down)
    r = client(tmp_path).get("/trending")
    assert r.status_code == 503 and "unreachable" in r.json()["detail"]
