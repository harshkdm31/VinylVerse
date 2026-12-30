import json

import pytest

from synth import make_song, write_wav
from vinylverse import cli
from vinylverse.discover.segment import hook_anchors, parse_clock
from vinylverse.lyrics import lrclib
from vinylverse.lyrics.lines import LyricLine
from vinylverse.lyrics.lrclib import Lyrics, LyricsError

CHORUS = ["the snow keeps falling down", "falling over me tonight"]


def lyrics_with_choruses(*starts, gap=2.0):
    lines = []
    for i, s in enumerate(starts):
        lines += [LyricLine(s - 6, s - 4, ["walking down an empty road", "nobody knows where I go"][i % 2])]
        lines += [LyricLine(s + k * gap, s + (k + 1) * gap, t) for k, t in enumerate(CHORUS)]
    return Lyrics("lrclib", lines)


def test_hook_anchors_from_synced_lyrics():
    seen = {}

    def fetch(title, artist, duration=None):
        seen.update(title=title, artist=artist, duration=duration)
        return lyrics_with_choruses(20.0, 50.0)

    got = hook_anchors("Snow", "Ada", 70.0, fetch=fetch)
    assert seen == {"title": "Snow", "artist": "Ada", "duration": 70.0}
    assert [a.time for a in got.anchors] == [20.0, 50.0]
    assert got.anchors[0].label == "lyrics hook (comes back 2 times)"
    assert "snow" not in got.note and "snow" not in got.anchors[0].label  # the words are never shown


@pytest.mark.parametrize("fetch, words", [
    (lambda *a, **k: None, "no timed lyrics"),
    (lambda *a, **k: Lyrics("lrclib", plain="words only"), "no timed lyrics"),
    (lambda *a, **k: Lyrics("lrclib", instrumental=True), "instrumental"),
    (lambda *a, **k: Lyrics("lrclib", [LyricLine(0, 1, "one line here"), LyricLine(1, 2, "another line here")]),
     "no line repeats"),
    (lambda *a, **k: lyrics_with_choruses(20.0, 200.0), "doesn't fit this recording"),
])
def test_no_hook_falls_back_with_a_reason(fetch, words):
    got = hook_anchors("Snow", "Ada", 70.0, fetch=fetch)
    assert got.anchors == [] and words in got.note and "from the audio" in got.note


def test_lookup_failures_and_missing_names():
    def down(*a, **k):
        raise LyricsError("LRCLIB is down")

    assert "LRCLIB is down" in hook_anchors("Snow", "Ada", 70.0, fetch=down).note
    assert "needs the song's title and artist" in hook_anchors("", "Ada", 70.0).note


@pytest.mark.parametrize("text, seconds", [("42", 42.0), ("42.5", 42.5), ("0:42", 42.0), ("1:02.5", 62.5)])
def test_parse_clock(text, seconds):
    assert parse_clock(text) == seconds


def test_parse_clock_errors():
    with pytest.raises(ValueError, match="isn't a time"):
        parse_clock("soon")
    with pytest.raises(ValueError, match="negative"):
        parse_clock("-3")


@pytest.fixture(scope="module")
def song(tmp_path_factory):
    s = make_song(bpm=124, seed=3)
    return write_wav(s, tmp_path_factory.mktemp("a") / "song.wav"), s


def test_analyze_with_the_hook(song, tmp_path, monkeypatch, capsys):
    path, s = song
    verse = s.section_starts[1]
    other = s.section_starts[4]
    monkeypatch.setattr(lrclib, "fetch", lambda t, a, duration=None: lyrics_with_choruses(verse + 0.3, other + 0.3))
    out = tmp_path / "out"
    assert cli.main(["analyze", str(path), "-o", str(out), "--segment", "hook", "--title", "Snow",
                     "--artist", "Ada"]) == 0
    seg = json.loads((out / "timing.json").read_text())["segment"]
    assert min(abs(seg["start"] - verse), abs(seg["start"] - other)) < 0.06  # opens on one of the choruses
    assert seg["reason"].startswith("lyrics hook")
    assert "found the hook" in capsys.readouterr().out


def test_analyze_with_a_sound_start(song, tmp_path):
    path, s = song
    out = tmp_path / "out"
    drop = s.section_starts[3]
    assert cli.main(["analyze", str(path), "-o", str(out), "--sound-start", f"0:{drop + 0.5:04.1f}"]) == 0
    seg = json.loads((out / "timing.json").read_text())["segment"]
    assert abs(seg["start"] - drop) < 0.06 and seg["reason"].startswith("trending sound starts")
    assert cli.main(["analyze", str(path), "-o", str(out), "--sound-start", "later"]) == 1
