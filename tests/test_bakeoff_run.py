import json

import pytest

from synth import make_song, write_wav
from test_direct import BAD_LANGUAGE, GOOD
from vinylverse.bakeoff.manifest import load_manifest
from vinylverse.bakeoff.run import reset, run_bakeoff, slug
from vinylverse.director.llm import FakeLLM


@pytest.fixture(scope="module")
def audio_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("audio")
    write_wav(make_song(bpm=124, seed=11), d / "s1.wav")
    write_wav(make_song(bpm=100, seed=3), d / "s2.wav")
    (d / "s1.lrc").write_text("[00:50.00] snow on the window\n[00:56.00] the light comes on")
    (d / "manifest.json").write_text(json.dumps({"name": "t", "songs": [
        {"id": "s1", "audio": "s1.wav", "title": "Snow", "artist": "Band", "lyrics_reference": "s1.lrc"},
        {"id": "s2", "audio": "s2.wav"}]}))
    return d


def fake_connect(replies):
    """One fake model per name, shared across songs, replying in order."""
    models = {}

    def connect(model):
        if model not in models:
            models[model] = FakeLLM(list(replies[model]), name=model)
        return models[model]
    return connect


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_runs_every_song_source_and_model(audio_dir, tmp_path):
    manifest = load_manifest(audio_dir / "manifest.json")
    lyrics_file = audio_dir / "s1.lrc"
    replies = {"fake:good": [GOOD, GOOD], "fake:shaky": [BAD_LANGUAGE, GOOD, BAD_LANGUAGE, BAD_LANGUAGE]}
    log = []
    out = run_bakeoff(manifest, ["fake:good", "fake:shaky"], [f"file:{lyrics_file}"], tmp_path / "b",
                      previews=True, scale=0.2, attempts=2, connect=fake_connect(replies), log=log.append)

    lyr = rows(out / "lyrics.jsonl")
    assert [(r["song"], r["found"]) for r in lyr] == [("s1", True), ("s2", True)]
    assert lyr[0]["score"]["wer"] == 0.0 and "score" not in lyr[1]

    mod = rows(out / "models.jsonl")
    assert [(r["song"], r["model"], r["ok"]) for r in mod] == [
        ("s1", "fake:good", True), ("s1", "fake:shaky", True), ("s2", "fake:good", True), ("s2", "fake:shaky", False)]
    assert mod[0]["first_try"] and not mod[1]["first_try"] and mod[1]["failed_gates"] == ["language"]
    assert mod[0]["lyrics"] == "reference" and mod[2]["lyrics"].startswith("file:")
    assert (out / mod[0]["preview"]).exists()
    assert (out / "songs/s1/models" / slug("fake:good") / "scene.py").exists()
    assert (out / "songs/s2/models" / slug("fake:shaky") / "scene_rejected.py").exists()
    assert any("s1 - Snow" in line for line in log)

    # A second run skips finished rows (and needs no model replies).
    log.clear()
    run_bakeoff(manifest, ["fake:good", "fake:shaky"], [], out, previews=False, connect=fake_connect({}),
                log=log.append)
    assert len(rows(out / "models.jsonl")) == 4 and sum("done earlier" in line for line in log) == 4

    reset(out)
    assert not (out / "models.jsonl").exists() and (out / "songs/s1/timing.json").exists()


def test_a_broken_song_does_not_stop_the_run(audio_dir, tmp_path):
    (tmp_path / "broken.mp3").write_bytes(b"\x00" * 2048)
    (tmp_path / "good.wav").write_bytes((audio_dir / "s2.wav").read_bytes())
    (tmp_path / "m.json").write_text(json.dumps({"songs": [{"id": "bad", "audio": "broken.mp3"},
                                                           {"id": "ok", "audio": "good.wav"}]}))
    out = run_bakeoff(load_manifest(tmp_path / "m.json"), ["fake:good"], [], tmp_path / "b", previews=False,
                      connect=fake_connect({"fake:good": [GOOD]}), log=lambda m: None)
    mod = rows(out / "models.jsonl")
    assert mod[0]["stage"] == "analysis" and not mod[0]["ok"] and mod[1]["ok"]


def test_run_command(audio_dir, tmp_path, monkeypatch, capsys):
    from vinylverse import director
    from vinylverse.cli import main

    monkeypatch.setattr(director, "connect", fake_connect({"fake:good": [GOOD, GOOD]}))
    out = tmp_path / "b"
    code = main(["bakeoff", "run", str(audio_dir / "manifest.json"), "--models", "fake:good",
                 "--lyrics-sources", "", "--no-previews", "-o", str(out)])
    assert code == 0
    text = capsys.readouterr().out
    assert "note: 2 songs; the plan is 10" in text and "next: vinylverse bakeoff blind" in text
    assert len(rows(out / "models.jsonl")) == 2
