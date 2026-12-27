import json

from test_clock import SHEET
from test_direct import GOOD
from vinylverse.cli import main
from vinylverse.director.brief import SongInfo
from vinylverse.director.cache import cache_key, cached_scene


def test_key_changes_with_anything_that_shapes_the_scene():
    base = cache_key(SHEET, SongInfo(title="A"), "fake:m")
    assert base == cache_key(SHEET, SongInfo(title="A"), "fake:m")
    assert base != cache_key(SHEET, SongInfo(title="B"), "fake:m")
    assert base != cache_key(SHEET, SongInfo(title="A", hint="neon"), "fake:m")
    assert base != cache_key(SHEET, SongInfo(title="A"), "fake:other")
    assert base != cache_key(dict(SHEET, bpm=121.0), SongInfo(title="A"), "fake:m")


def test_cached_scene_needs_a_matching_successful_report(tmp_path):
    assert cached_scene(tmp_path, "k") is None
    (tmp_path / "scene.py").write_text("x")
    (tmp_path / "director.json").write_text(json.dumps({"ok": True, "key": "k"}))
    assert cached_scene(tmp_path, "k") == tmp_path / "scene.py"
    assert cached_scene(tmp_path, "other") is None
    (tmp_path / "director.json").write_text(json.dumps({"ok": False, "key": "k"}))
    assert cached_scene(tmp_path, "k") is None


def test_direct_reuses_until_asked_not_to(tmp_path, monkeypatch, capsys):
    from vinylverse import director
    from vinylverse.director.llm import FakeLLM

    calls = []

    def connect(spec, **kw):
        calls.append(spec)
        return FakeLLM([GOOD], name=spec)

    monkeypatch.setattr(director, "connect", connect)
    (tmp_path / "timing.json").write_text(json.dumps(SHEET))
    args = ["direct", str(tmp_path), "--model", "fake:m", "--title", "A", "--no-sandbox"]
    assert main(args) == 0 and main(args) == 0
    assert len(calls) == 1 and "reusing the scene" in capsys.readouterr().out
    assert main(args + ["--redirect"]) == 0 and len(calls) == 2
    assert main(["direct", str(tmp_path), "--model", "fake:m", "--title", "B", "--no-sandbox"]) == 0
    assert len(calls) == 3
