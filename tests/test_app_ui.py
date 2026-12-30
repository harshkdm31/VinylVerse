from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from test_app_api import RecordingQueue
from vinylverse.app.api import Settings, create_app
from vinylverse.app.client import ApiError, Client

UI = str(Path(__file__).parents[1] / "src" / "vinylverse" / "app" / "ui.py")


def test_client_talks_to_the_api(tmp_path):
    app = create_app(Settings(data_dir=tmp_path, token="tok"), queue=RecordingQueue())
    api = Client(token="tok", http=TestClient(app))
    assert api.health()["ok"] and "bloom" in api.options()["examples"]
    with pytest.raises(ApiError) as err:
        api.create("notes.txt", b"hi", scene="example:classic", start=None)
    assert err.value.status == 400 and "unsupported file type" in str(err.value)
    with pytest.raises(ApiError) as err:
        Client(token="nope", http=TestClient(app)).jobs()
    assert err.value.status == 401


def test_client_reports_an_unreachable_api():
    with pytest.raises(ApiError, match="can't reach") as err:
        Client(url="http://127.0.0.1:9", token="").health()
    assert err.value.status == 0


class FakeApi:
    def __init__(self, job=None, files=None):
        self._job, self._files, self.created = job, files or {}, []

    def options(self):
        return {"examples": ["bloom", "classic"], "lyrics_sources": ["none", "auto"], "default_model": "",
                "max_upload_mb": 100}

    def trending(self, limit=25):
        return {"updated": 1767000000, "charts": ["apple:us"], "errors": {}, "stale": False,
                "songs": [{"title": "Last Snow", "artist": "Ada"}, {"title": "Neon", "artist": "Cy"}]}

    def jobs(self, limit=20):
        return {"jobs": [self._job] if self._job else [], "queued": 0}

    def job(self, job_id):
        if not self._job or job_id != self._job["id"]:
            raise ApiError(404, "no such job")
        return self._job

    def file(self, job_id, name):
        return self._files[name]


def job(status, files=(), **kw):
    return {"id": "abc123", "status": status, "stage": kw.pop("stage", ""), "progress": kw.pop("progress", 0),
            "message": "", "error": kw.pop("error", ""), "parent": None, "created": 1767000000,
            "options": {"title": "Last Snow", "artist": "Ada", "scale": 1.0}, "files": list(files), **kw}


def run(api, job_id=None):
    at = AppTest.from_file(UI, default_timeout=30)
    at.session_state["client"] = api
    if job_id:
        at.session_state["job"] = job_id
    return at.run()


def test_ui_shows_the_upload_form():
    at = run(FakeApi())
    assert not at.exception
    assert at.title[0].value == "VinylVerse"
    assert [s.label for s in at.selectbox][:2] == ["Scene", "Lyrics"]
    assert "Example: bloom" in at.selectbox[0].options


def test_ui_says_when_the_api_is_down():
    class Down(FakeApi):
        def options(self):
            raise ApiError(0, "can't reach the VinylVerse API")

    at = run(Down())
    assert "vinylverse serve" in at.error[0].value


def test_ui_shows_a_finished_job():
    files = {"clip.mp4": b"mp4", "scene.py": b"scene = Scene()\n"}
    at = run(FakeApi(job("done", files, stage="done", progress=1.0), files), job_id="abc123")
    assert not at.exception
    assert at.subheader[0].value == "Last Snow — Ada"
    assert "scene = Scene()" in at.code[0].value
    assert any(b.label == "New scene" for b in at.button)


def test_ui_shows_a_failure():
    at = run(FakeApi(job("failed", stage="scene", error="no director model set")), job_id="abc123")
    assert "failed at \"Choosing the scene\": no director model set" in at.error[0].value


def test_picking_a_trending_song_fills_the_form():
    at = run(FakeApi())
    use = [b for b in at.button if b.label == "Use"]
    assert len(use) == 2
    use[1].click().run()
    assert at.text_input(key="form_title").value == "Neon" and at.text_input(key="form_artist").value == "Cy"
    assert at.radio(key="form_segment").value == "hook"


def test_charts_down_still_shows_the_form():
    class NoCharts(FakeApi):
        def trending(self, limit=25):
            raise ApiError(503, "the charts can't be read right now")

    at = run(NoCharts())
    assert not at.exception and any("can't be read" in c.value for c in at.caption)
    assert at.text_input(key="form_title").value == ""
