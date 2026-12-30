import json
import shutil

import pytest

from synth import make_song, write_wav
from test_direct import BAD_LANGUAGE, GOOD
from vinylverse.app.pipeline import run_job
from vinylverse.app.store import JobStore
from vinylverse.director.llm import FakeLLM


@pytest.fixture(scope="module")
def song(tmp_path_factory):
    return write_wav(make_song(bpm=124, seed=11), tmp_path_factory.mktemp("a") / "song.wav")


def new_job(store, song, **options):
    job = store.create({"audio": "input.wav", "scale": 0.2, **options})
    shutil.copy(song, store.folder(job.id) / "input.wav")
    return job


def test_example_scene_job_runs_to_the_end(tmp_path, song):
    store = JobStore(tmp_path)
    job = new_job(store, song, scene="example:bloom", lyrics_source="none")
    seen = []
    original = store.update

    def spy(job_id, **fields):
        seen.append(fields.get("stage"))
        return original(job_id, **fields)

    store.update = spy
    run_job(store, job.id)
    done = store.get(job.id)
    assert done.status == "done" and done.progress == 1.0 and done.finished
    folder = store.folder(job.id)
    for name in ("timing.json", "segment.wav", "scene.py", "preview.png", "clip.mp4", "clip_silent.mp4"):
        assert (folder / name).exists(), name
    order = [s for i, s in enumerate(seen) if s and (i == 0 or seen[i - 1] != s)]
    assert order[:5] == ["analyse", "lyrics", "scene", "render", "finish"]


def test_director_job_and_regenerate_reuse_the_analysis(tmp_path, song):
    store = JobStore(tmp_path)
    llm = FakeLLM([BAD_LANGUAGE, GOOD, GOOD])
    job = new_job(store, song, scene="director", model="fake:m", title="Snow")
    run_job(store, job.id, connect=lambda m: llm)
    assert store.get(job.id).status == "done"
    assert json.loads((store.folder(job.id) / "director.json").read_text())["attempts"] == 2

    again = store.create({"scene": "director", "model": "fake:m", "title": "Snow", "redirect": True, "scale": 0.2},
                         parent=job.id)
    run_job(store, again.id, connect=lambda m: llm)
    assert store.get(again.id).status == "done" and len(llm.calls) == 3
    assert (store.folder(again.id) / "timing.json").read_text() == (store.folder(job.id) / "timing.json").read_text()


def test_bad_audio_fails_cleanly(tmp_path):
    store = JobStore(tmp_path)
    job = store.create({"audio": "input.mp3", "scene": "example:classic"})
    (store.folder(job.id) / "input.mp3").write_bytes(b"\x00" * 4096)
    run_job(store, job.id)
    failed = store.get(job.id)
    assert failed.status == "failed" and failed.stage == "analyse" and "ffmpeg" in failed.error
    assert (store.folder(job.id) / "error.log").exists()


def test_director_failure_is_reported(tmp_path, song):
    store = JobStore(tmp_path)
    job = new_job(store, song, scene="director", model="fake:m")
    run_job(store, job.id, connect=lambda m: FakeLLM([BAD_LANGUAGE] * 4))
    failed = store.get(job.id)
    assert failed.status == "failed" and failed.stage == "scene" and "couldn't write a usable scene" in failed.error


def test_director_needs_a_model(tmp_path, song, monkeypatch):
    monkeypatch.delenv("VINYLVERSE_MODEL", raising=False)
    store = JobStore(tmp_path)
    job = new_job(store, song, scene="director")
    run_job(store, job.id)
    assert "no director model set" in store.get(job.id).error


def test_hook_and_sound_start_jobs(tmp_path, song, monkeypatch):
    from synth import make_song  # same song as the fixture
    from vinylverse.lyrics import lrclib
    from vinylverse.lyrics.lines import LyricLine
    from vinylverse.lyrics.lrclib import Lyrics

    s = make_song(bpm=124, seed=11)
    verse = s.section_starts[1]
    chorus = ["the snow keeps falling down", "falling over me tonight"]
    lines = [LyricLine(t + k * 2, t + k * 2 + 2, c) for t in (verse + 0.3, s.section_starts[4] + 0.3)
             for k, c in enumerate(chorus)]
    monkeypatch.setattr(lrclib, "fetch", lambda t, a, duration=None: Lyrics("lrclib", lines))
    store = JobStore(tmp_path)
    job = new_job(store, song, scene="example:classic", segment="hook", title="Snow", artist="Ada",
                  lyrics_source="none")
    run_job(store, job.id)
    seg = json.loads((store.folder(job.id) / "timing.json").read_text())["segment"]
    assert store.get(job.id).status == "done" and seg["reason"].startswith("lyrics hook")

    drop = s.section_starts[3]
    job = new_job(store, song, scene="example:classic", sound_start=drop + 0.5, lyrics_source="none")
    run_job(store, job.id)
    seg = json.loads((store.folder(job.id) / "timing.json").read_text())["segment"]
    assert abs(seg["start"] - drop) < 0.06 and seg["reason"].startswith("trending sound starts")
