import threading
import time

import pytest

from vinylverse.app.store import JobStore


@pytest.fixture
def store(tmp_path):
    return JobStore(tmp_path / "data")


def test_create_get_update(store):
    job = store.create({"title": "Song"})
    assert job.status == "queued" and store.folder(job.id).is_dir()
    got = store.get(job.id)
    assert got.options == {"title": "Song"} and got.created == job.created
    store.update(job.id, status="running", stage="analyse", progress=0.1, message="analysing")
    got = store.get(job.id)
    assert (got.status, got.stage, got.progress, got.message) == ("running", "analyse", 0.1, "analysing")
    assert got.updated >= got.created


def test_rejects_bad_updates_and_ids(store):
    job = store.create({})
    with pytest.raises(ValueError):
        store.update(job.id, status="exploded")
    with pytest.raises(ValueError):
        store.update(job.id, id="other")
    assert store.get("../etc") is None
    with pytest.raises(ValueError):
        store.folder("../etc")


def test_list_newest_first_and_count(store):
    ids = [store.create({"n": i}).id for i in range(3)]
    assert [j.id for j in store.list()] == ids[::-1]
    store.update(ids[0], status="done")
    assert store.count("done") == 1 and store.count("queued") == 2


def test_parent_and_delete(store):
    first = store.create({})
    second = store.create({}, parent=first.id)
    assert store.get(second.id).parent == first.id
    store.delete(first.id)
    assert store.get(first.id) is None and not store.folder(first.id).exists()


def test_older_than_only_finished_jobs(store):
    a, b = store.create({}), store.create({})
    store.update(a.id, status="done")
    time.sleep(0.05)
    assert [j.id for j in store.older_than(0.01)] == [a.id]


def test_survives_reopening_and_threads(tmp_path):
    store = JobStore(tmp_path / "d")
    job = store.create({})

    def bump(i):
        store.update(job.id, progress=i / 100)

    threads = [threading.Thread(target=bump, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert JobStore(tmp_path / "d").get(job.id).id == job.id
