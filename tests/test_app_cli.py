import pytest

from vinylverse import cli


def test_serve_builds_the_app_and_runs_uvicorn(tmp_path, monkeypatch):
    import uvicorn

    seen = {}
    monkeypatch.delenv("VINYLVERSE_REDIS_URL", raising=False)
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: seen.update(app=app, **kw))
    assert cli.main(["serve", "--data", str(tmp_path), "--port", "8123"]) == 0
    assert seen["port"] == 8123 and seen["host"] == "127.0.0.1"
    assert seen["app"].state.queue.kind == "local" and (tmp_path / "jobs.sqlite").exists()


def test_serve_with_redis_needs_a_url(tmp_path, monkeypatch):
    monkeypatch.delenv("VINYLVERSE_REDIS_URL", raising=False)
    with pytest.raises(RuntimeError, match="VINYLVERSE_REDIS_URL"):
        cli.main(["serve", "--data", str(tmp_path), "--queue", "redis"])


def test_worker_runs_the_redis_worker(tmp_path, monkeypatch):
    import vinylverse.app.queue as queue

    seen = {}
    monkeypatch.setattr(queue, "run_worker", lambda data, url=None, burst=False: seen.update(data=data, url=url,
                                                                                            burst=burst))
    assert cli.main(["worker", "--data", str(tmp_path), "--redis-url", "redis://r:6379/0", "--burst"]) == 0
    assert seen == {"data": str(tmp_path), "url": "redis://r:6379/0", "burst": True}
