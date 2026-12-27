import json

import pytest

from test_clock import SHEET
from test_direct import BAD_LANGUAGE, GOOD
from vinylverse import director
from vinylverse.cli import main
from vinylverse.director.llm import FakeLLM


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "timing.json").write_text(json.dumps(SHEET))
    return tmp_path


@pytest.fixture
def fake(monkeypatch):
    holder = {}

    def connect(spec, **kw):
        holder["llm"] = FakeLLM(holder["replies"], name=spec)
        return holder["llm"]

    monkeypatch.setattr(director, "connect", connect)
    return holder


def test_direct_writes_the_scene(folder, fake, capsys, tmp_path):
    lyrics = tmp_path / "lyrics.txt"
    lyrics.write_text("cold light on the window")
    fake["replies"] = [BAD_LANGUAGE, GOOD]
    code = main(["direct", str(folder), "--model", "fake:m", "--title", "Snowfall", "--lyrics", str(lyrics),
                 "--hint", "quiet", "--no-sandbox"])
    assert code == 0
    out = capsys.readouterr().out
    assert 'scene: "Last snow on the record." (snow_diorama, winter) after 2 attempt(s)' in out
    assert (folder / "scene.py").exists() and (folder / "plan.md").exists()
    brief = fake["llm"].calls[0][1][0].content
    assert 'Song: "Snowfall"' in brief and "cold light on the window" in brief and "quiet" in brief


def test_direct_failure_keeps_the_draft(folder, fake, capsys):
    fake["replies"] = [BAD_LANGUAGE] * 2
    assert main(["direct", str(folder), "--model", "fake:m", "--attempts", "2", "--no-sandbox"]) == 1
    err = capsys.readouterr().err
    assert "after 2 attempts" in err and "scene_rejected.py" in err
    assert (folder / "scene_rejected.py").exists()


def test_direct_needs_a_model(folder, monkeypatch, capsys):
    monkeypatch.delenv("VINYLVERSE_MODEL", raising=False)
    assert main(["direct", str(folder)]) == 1
    assert "--model provider:model" in capsys.readouterr().err


def test_model_from_environment(folder, fake, monkeypatch):
    monkeypatch.setenv("VINYLVERSE_MODEL", "fake:from-env")
    fake["replies"] = [GOOD]
    assert main(["direct", str(folder), "--no-sandbox"]) == 0
    assert fake["llm"].name == "fake:from-env"


def test_direct_needs_an_analysed_folder(tmp_path, capsys):
    assert main(["direct", str(tmp_path), "--model", "fake:m"]) == 1
    assert "run `vinylverse analyze" in capsys.readouterr().err


def test_clip_with_the_director(tmp_path, fake, capsys):
    from synth import make_song, write_wav

    song = write_wav(make_song(bpm=124, seed=11), tmp_path / "song.wav")
    out = tmp_path / "out"
    fake["replies"] = [GOOD]
    code = main(["clip", song, "-o", str(out), "--scale", "0.2", "--director", "--model", "fake:m",
                 "--title", "Demo", "--no-sandbox"])
    assert code == 0, capsys.readouterr().err
    text = capsys.readouterr().out
    assert "directing:" in text and "scene: scene.py (snow_diorama, winter)" in text
    for name in ("scene.py", "plan.md", "director.json", "clip.mp4"):
        assert (out / name).exists()


def test_clip_director_failure(tmp_path, fake, capsys):
    from synth import make_song, write_wav

    song = write_wav(make_song(bpm=124, seed=11), tmp_path / "song.wav")
    fake["replies"] = [BAD_LANGUAGE]
    code = main(["clip", song, "-o", str(tmp_path / "out"), "--scale", "0.2", "--director", "--model", "fake:m",
                 "--attempts", "1", "--no-sandbox"])
    assert code == 1
    assert "render a bundled scene with --example" in capsys.readouterr().err
