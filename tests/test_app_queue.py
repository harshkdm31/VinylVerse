import shutil
import socket
import subprocess
import time

import pytest

from synth import make_song, write_wav
from vinylverse.app.queue import LocalQueue, RedisQueue, make_queue, run_worker
from vinylverse.app.store import JobStore


@pytest.fixture(scope="module")
def song(tmp_path_factory):
    return write_wav(make_song(bpm=124, seed=11), tmp_path_factory.mktemp("a") / "song.wav")


def new_job(store, song):
    job = store.create({"audio": "input.wav", "scene": "example:classic", "scale": 0.2})
    shutil.copy(song, store.folder(job.id) / "input.wav")
    return job


def wait_for(store, job_id, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        if store.get(job_id).status in ("done", "failed"):
            return store.get(job_id)
        time.sleep(0.2)
    raise TimeoutError


def test_local_queue_runs_jobs_in_the_background(tmp_path, song):
    store = JobStore(tmp_path)
    queue = LocalQueue(store)
    job = new_job(store, song)
    queue.submit(job.id)
    assert wait_for(store, job.id).status == "done"
    queue.shutdown()


def test_choosing_a_queue(tmp_path, monkeypatch):
    store = JobStore(tmp_path)
    monkeypatch.delenv("VINYLVERSE_REDIS_URL", raising=False)
    monkeypatch.delenv("VINYLVERSE_QUEUE", raising=False)
    assert make_queue(store).kind == "local"
    with pytest.raises(RuntimeError, match="VINYLVERSE_REDIS_URL"):
        make_queue(store, kind="redis")
    with pytest.raises(RuntimeError, match="unknown queue"):
        make_queue(store, kind="kafka")


@pytest.fixture
def redis_url():
    if not shutil.which("redis-server"):
        pytest.skip("redis-server not installed")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = subprocess.Popen(["redis-server", "--port", str(port), "--save", "", "--appendonly", "no"],
                            stdout=subprocess.DEVNULL)
    time.sleep(0.5)
    yield f"redis://127.0.0.1:{port}/0"
    proc.terminate()
    proc.wait()


def test_redis_queue_and_worker(tmp_path, song, redis_url):
    store = JobStore(tmp_path)
    queue = make_queue(store, url=redis_url)
    assert isinstance(queue, RedisQueue)
    job = new_job(store, song)
    queue.submit(job.id)
    assert queue.waiting() == 1
    run_worker(tmp_path, url=redis_url, burst=True)  # works through the queue, then stops
    assert store.get(job.id).status == "done" and queue.waiting() == 0
