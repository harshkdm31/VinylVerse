import pytest
from fastapi.testclient import TestClient

from test_app_api import RecordingQueue
from vinylverse.app.api import Settings, create_app


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(Settings(data_dir=tmp_path, token="s3cret-token"), queue=RecordingQueue()))


def test_health_is_open(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("header", [None, "Bearer wrong", "s3cret-token", "Basic s3cret-token", "Bearer "])
def test_everything_else_needs_the_token(client, header):
    headers = {"Authorization": header} if header else {}
    for method, url in (("get", "/jobs"), ("get", "/jobs/abc"), ("post", "/jobs"), ("delete", "/jobs/abc"),
                        ("get", "/jobs/abc/files/clip.mp4"), ("post", "/jobs/abc/again")):
        r = getattr(client, method)(url, headers=headers)
        assert r.status_code == 401, (method, url)
        assert r.headers["www-authenticate"] == "Bearer"


def test_the_right_token_gets_in(client):
    r = client.get("/jobs", headers={"Authorization": "Bearer s3cret-token"})
    assert r.status_code == 200 and r.json()["jobs"] == []
    assert client.get("/jobs/abc", headers={"Authorization": "bearer s3cret-token"}).status_code == 404


def test_no_token_means_open(tmp_path):
    client = TestClient(create_app(Settings(data_dir=tmp_path, token=""), queue=RecordingQueue()))
    assert client.get("/jobs").status_code == 200


def test_settings_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("VINYLVERSE_API_TOKEN", "abc")
    monkeypatch.setenv("VINYLVERSE_KEEP_DAYS", "2.5")
    monkeypatch.setenv("VINYLVERSE_MAX_WAITING", "3")
    settings = Settings()
    assert (settings.token, settings.keep_days, settings.max_waiting) == ("abc", 2.5, 3)
