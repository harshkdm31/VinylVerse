import pytest
from fastapi.testclient import TestClient

from synth import make_song, write_wav
from vinylverse.app.api import Settings, create_app


class RecordingQueue:
    kind = "test"

    def __init__(self):
        self.submitted = []

    def submit(self, job_id):
        self.submitted.append(job_id)

    def waiting(self):
        return len(self.submitted)


@pytest.fixture(scope="module")
def song_bytes(tmp_path_factory):
    return open(write_wav(make_song(bpm=124, seed=11), tmp_path_factory.mktemp("a") / "song.wav"), "rb").read()


@pytest.fixture
def app_client(tmp_path):
    queue = RecordingQueue()
    app = create_app(Settings(data_dir=tmp_path, max_upload_mb=5), queue=queue)
    return TestClient(app), queue, app.state.store


def upload(client, data, name="song.wav", **fields):
    return client.post("/jobs", files={"audio": (name, data, "audio/wav")}, data=fields)


def test_health(app_client):
    client, _, _ = app_client
    assert client.get("/health").json() == {"ok": True, "queue": "test"}


def test_upload_creates_and_queues_a_job(app_client, song_bytes):
    client, queue, store = app_client
    r = upload(client, song_bytes, title=" Snow ", scene="example:last_snow", lyrics_source="none", scale="0.5")
    assert r.status_code == 202
    job = r.json()
    assert job["status"] == "queued" and queue.submitted == [job["id"]]
    assert job["options"]["title"] == "Snow" and job["options"]["scale"] == 0.5
    assert job["options"]["audio"] == "input.wav" and job["options"]["filename"] == "song.wav"
    assert (store.folder(job["id"]) / "input.wav").stat().st_size == len(song_bytes)


@pytest.mark.parametrize("fields, words", [
    ({"scene": "example:nope"}, "scene must be"),
    ({"scene": "rm -rf"}, "scene must be"),
    ({"model": "justaname"}, "provider:model"),
    ({"lyrics_source": "genius"}, "lyrics_source"),
    ({"tempo_scale": "3"}, "tempo_scale"),
    ({"scale": "2"}, "scale"),
    ({"start": "20", "end": "10"}, "end must be after start"),
    ({"title": "x" * 200}, "longer than 120"),
])
def test_bad_options_are_refused_before_saving(app_client, song_bytes, fields, words):
    client, queue, store = app_client
    r = upload(client, song_bytes, **fields)
    assert r.status_code == 400 and words in r.json()["detail"]
    assert queue.submitted == [] and store.list() == []


def test_bad_files_are_refused_and_cleaned_up(app_client, song_bytes):
    client, queue, store = app_client
    assert "unsupported file type" in upload(client, b"text", name="notes.txt").json()["detail"]
    assert upload(client, b"\x00" * 4096, name="broken.mp3").status_code == 400
    assert upload(client, b"0" * (6 * 1024 * 1024)).status_code == 413
    assert queue.submitted == [] and store.list() == []


def test_too_short_song_is_refused(app_client, tmp_path):
    import numpy as np
    import soundfile as sf

    short = tmp_path / "short.wav"
    sf.write(short, np.zeros(22050 * 5, dtype=np.float32) + 0.1, 22050)
    r = upload(app_client[0], short.read_bytes())
    assert r.status_code == 400 and "15 s to 10 min" in r.json()["detail"]
