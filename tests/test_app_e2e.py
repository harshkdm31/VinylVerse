"""The whole app over real HTTP: API server, local queue, director over an OpenAI-style API, render, download."""

import json
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from fake_server import FakeServer
from synth import make_song, write_wav
from test_direct import GOOD
from vinylverse.app.api import Settings, create_app
from vinylverse.app.client import Client
from vinylverse.app.queue import LocalQueue
from vinylverse.app.store import JobStore


def reply(text):
    return (200, {"choices": [{"message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
                  "usage": {"prompt_tokens": 1, "completion_tokens": 1}}, None)


@pytest.fixture
def stack(tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    model = FakeServer([reply(GOOD), reply(GOOD)])
    monkeypatch.setenv("OPENAI_BASE_URL", model.url + "/v1")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("VINYLVERSE_MODEL", "openai:test-model")

    store = JobStore(tmp_path / "data")
    queue = LocalQueue(store)
    app = create_app(Settings(data_dir=tmp_path / "data", token="e2e-token"), queue=queue)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield Client(url=f"http://127.0.0.1:{port}", token="e2e-token"), model, tmp_path
    server.should_exit = True
    thread.join(10)
    queue.shutdown()
    model.close()


def wait(api, job_id, timeout=240):
    seen = set()
    end = time.time() + timeout
    while time.time() < end:
        job = api.job(job_id)
        seen.add(job["stage"])
        if job["status"] in ("done", "failed"):
            return job, seen
        time.sleep(0.25)
    raise TimeoutError(job_id)


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_upload_to_download(stack):
    api, model, tmp = stack
    song = Path(write_wav(make_song(bpm=124, seed=5), tmp / "song.wav"))
    created = api.create("song.wav", song.read_bytes(), title="Night Drive", artist="Test", scene="director",
                         lyrics_source="none", hint="city at night", scale=0.25)
    job, stages = wait(api, created["id"])
    assert job["status"] == "done", job["error"]
    assert {"analyse", "scene", "render"} <= stages
    assert {"clip.mp4", "preview.png", "scene.py", "plan.md", "director.json"} <= set(job["files"])

    clip = tmp / "clip.mp4"
    clip.write_bytes(api.file(job["id"], "clip.mp4"))
    info = probe(clip)
    kinds = sorted(s["codec_type"] for s in info["streams"])
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert kinds == ["audio", "video"] and (video["width"], video["height"]) == (270, 480)
    assert 15 <= float(info["format"]["duration"]) <= 31

    brief = json.dumps(model.requests[0]["body"])
    assert "Night Drive" in brief and "city at night" in brief
    assert model.requests[0]["headers"]["authorization"] == "Bearer test-key"

    child, _ = wait(api, api.again(job["id"], hint="rain")["id"])
    assert child["status"] == "done" and child["parent"] == job["id"] and len(model.requests) == 2
    assert "rain" in json.dumps(model.requests[1]["body"])

    api.delete(child["id"])
    assert [j["id"] for j in api.jobs()["jobs"]] == [job["id"]]
