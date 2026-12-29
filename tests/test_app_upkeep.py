import time

from fastapi.testclient import TestClient

from test_app_api import RecordingQueue
from vinylverse.app.api import Settings, create_app
from vinylverse.app.queue import LocalQueue
from vinylverse.app.store import JobStore
from vinylverse.app.upkeep import DAY, Janitor, fail_orphans, remove_old_jobs


def aged(store, status, days):
    job = store.create({})
    store.update(job.id, status=status)
    store._db.execute("UPDATE jobs SET created=? WHERE id=?", (time.time() - days * DAY, job.id))
    return job


def test_old_finished_jobs_are_removed(tmp_path):
    store = JobStore(tmp_path)
    old_done, old_failed = aged(store, "done", 8), aged(store, "failed", 30)
    recent, old_running = aged(store, "done", 1), aged(store, "running", 9)
    assert remove_old_jobs(store, keep_days=7) == 2
    assert {j.id for j in store.list()} == {recent.id, old_running.id}
    assert not store.folder(old_done.id).exists() and not store.folder(old_failed.id).exists()
    assert remove_old_jobs(store, keep_days=0) == 0


def test_janitor_runs_in_the_background(tmp_path):
    store = JobStore(tmp_path)
    aged(store, "done", 10)
    janitor = Janitor(store, keep_days=7, every=0.05)
    janitor.start()
    time.sleep(0.3)
    janitor.stop()
    assert store.list() == []


def test_orphans_fail_on_a_local_restart(tmp_path):
    store = JobStore(tmp_path)
    waiting, running, done = aged(store, "queued", 0), aged(store, "running", 0), aged(store, "done", 0)
    assert fail_orphans(store) == 2
    assert "restarted" in store.get(waiting.id).error and store.get(running.id).status == "failed"
    assert store.get(done.id).status == "done"

    again = store.create({})
    create_app(Settings(data_dir=tmp_path), queue=LocalQueue(store)).state.queue.shutdown()
    assert store.get(again.id).status == "failed"


def test_redis_jobs_are_not_orphaned(tmp_path):
    store = JobStore(tmp_path)
    waiting = store.create({})
    queue = RecordingQueue()
    queue.kind = "redis"
    create_app(Settings(data_dir=tmp_path), queue=queue)
    assert store.get(waiting.id).status == "queued"


def test_too_many_waiting_jobs_are_refused(tmp_path):
    from test_app_api import upload

    app = create_app(Settings(data_dir=tmp_path, max_waiting=1), queue=RecordingQueue())
    with TestClient(app) as client:  # runs the lifespan, so the janitor starts and stops
        store = app.state.store
        store.create({})
        r = upload(client, b"anything")
        assert r.status_code == 429 and r.headers["retry-after"] == "60"
        assert len(store.list()) == 1
