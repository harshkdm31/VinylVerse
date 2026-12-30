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


def test_status_list_and_delete(app_client, song_bytes):
    client, _, store = app_client
    first = upload(client, song_bytes, lyrics_source="none").json()
    second = upload(client, song_bytes, lyrics_source="none").json()
    assert first["files"] == []

    status = client.get(f"/jobs/{first['id']}").json()
    assert status["status"] == "queued" and status["progress"] == 0
    store.update(first["id"], status="running", stage="render", progress=0.5, message="rendering frame 9 of 18")
    (store.folder(first["id"]) / "preview.png").write_bytes(b"png")
    status = client.get(f"/jobs/{first['id']}").json()
    assert (status["stage"], status["progress"], status["files"]) == ("render", 0.5, ["preview.png"])

    listed = client.get("/jobs?limit=5").json()
    assert [j["id"] for j in listed["jobs"]] == [second["id"], first["id"]] and listed["queued"] == 1

    assert client.delete(f"/jobs/{first['id']}").status_code == 409
    store.update(first["id"], status="done")
    assert client.delete(f"/jobs/{first['id']}").status_code == 204
    assert client.get(f"/jobs/{first['id']}").status_code == 404
    assert not store.folder(first["id"]).exists()


@pytest.mark.parametrize("job_id", ["nope", "..%2F..%2Fetc", "a.b"])
def test_unknown_jobs_are_404(app_client, job_id):
    assert app_client[0].get(f"/jobs/{job_id}").status_code == 404


def test_downloads_only_serve_named_outputs(app_client, song_bytes):
    client, _, store = app_client
    job = upload(client, song_bytes, title="Last Snow", artist="Ada", lyrics_source="none").json()
    folder = store.folder(job["id"])
    url = f"/jobs/{job['id']}/files"

    r = client.get(f"{url}/clip.mp4")
    assert r.status_code == 404 and "isn't ready yet" in r.json()["detail"]
    (folder / "clip.mp4").write_bytes(b"mp4 bytes")
    (folder / "scene.py").write_text("scene = Scene()\n")
    r = client.get(f"{url}/clip.mp4?download=true")
    assert r.status_code == 200 and r.content == b"mp4 bytes" and r.headers["content-type"] == "video/mp4"
    assert 'filename="vinylverse-ada-last-snow.mp4"' in r.headers["content-disposition"]
    r = client.get(f"{url}/scene.py")
    assert r.headers["content-type"].startswith("text/plain") and "content-disposition" not in r.headers
    for name in ("input.wav", "error.log", "..%2F..%2Fjobs.sqlite", "lyrics.txt"):
        assert client.get(f"{url}/{name}").status_code == 404


def test_download_names():
    from vinylverse.app.api import _download_name
    from vinylverse.app.store import Job

    assert _download_name(Job("abc", options={"title": "Ünïcode! Song"}), "clip_silent.mp4") == \
        "vinylverse-n-code-song-clip-silent.mp4"
    assert _download_name(Job("abc123"), "preview.png") == "vinylverse-abc123-preview.png"


def test_again_makes_a_child_job(app_client, song_bytes):
    client, queue, store = app_client
    parent = upload(client, song_bytes, title="Snow", scene="director", model="fake:m", hint="cold",
                    lyrics_source="none", scale="0.5").json()

    assert client.post(f"/jobs/{parent['id']}/again").status_code == 409  # still queued
    store.update(parent["id"], status="failed")
    r = client.post(f"/jobs/{parent['id']}/again")
    assert r.status_code == 409 and "upload it again" in r.json()["detail"]  # failed before analysis

    (store.folder(parent["id"]) / "timing.json").write_text("{}")
    store.update(parent["id"], status="done")
    child = client.post(f"/jobs/{parent['id']}/again", data={"hint": "warmer", "scale": "1"}).json()
    assert child["parent"] == parent["id"] and queue.submitted[-1] == child["id"]
    opts = child["options"]
    assert (opts["hint"], opts["scale"], opts["title"], opts["scene"], opts["model"]) == \
        ("warmer", 1.0, "Snow", "director", "fake:m")
    assert opts["redirect"] is True and opts["audio"] == "input.wav"

    r = client.post(f"/jobs/{parent['id']}/again", data={"scene": "example:nope"})
    assert r.status_code == 400
    assert client.post("/jobs/missing/again").status_code == 404


def test_segment_options(app_client, song_bytes):
    client, _, _ = app_client
    job = upload(client, song_bytes, segment="hook", sound_start="0:42", lyrics_source="none").json()
    assert (job["options"]["segment"], job["options"]["sound_start"]) == ("hook", 42.0)
    assert upload(client, song_bytes).json()["options"]["sound_start"] is None
    assert "segment must be" in upload(client, song_bytes, segment="viral").json()["detail"]
    assert "isn't a time" in upload(client, song_bytes, sound_start="soon").json()["detail"]
    assert client.get("/options").json()["segments"] == ["auto", "hook"]
