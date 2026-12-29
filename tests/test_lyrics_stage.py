import json

import pytest

from test_clock import SHEET
from vinylverse.cli import main
from vinylverse.lyrics import lrclib, stage
from vinylverse.lyrics.lines import LyricLine
from vinylverse.lyrics.lrclib import Lyrics, LyricsError


@pytest.fixture
def folder(tmp_path):
    sheet = dict(SHEET, segment={"start": 10.0, "end": 14.0, "duration": 4.0, "reason": "test"})
    (tmp_path / "timing.json").write_text(json.dumps(sheet))
    return tmp_path


def test_file_source_lrc_lines_land_in_clip_time(folder, tmp_path):
    lrc = tmp_path / "song.lrc"
    lrc.write_text("[00:09.00] before\n[00:11.00] during\n[00:13.50] crossing the end\n[00:20.00] after")
    timing = stage.attach(folder, stage.get_lyrics(f"file:{lrc}", folder))
    assert timing["lyrics_source"] == "file:song.lrc"
    assert [(l["start"], l["text"]) for l in timing["lyrics"]] == [(0.0, "before"), (1.0, "during"),
                                                                   (3.5, "crossing the end")]
    assert "after" in (folder / "lyrics.txt").read_text()


def test_plain_file_gives_words_but_no_timed_lines(folder, tmp_path):
    txt = tmp_path / "words.txt"
    txt.write_text("just words\nno times")
    timing = stage.attach(folder, stage.get_lyrics(f"file:{txt}", folder))
    assert timing["lyrics"] == [] and (folder / "lyrics.txt").read_text() == "just words\nno times\n"


def test_auto_prefers_lrclib_then_whisper(folder, monkeypatch):
    monkeypatch.setattr(lrclib, "fetch", lambda t, a, **k: Lyrics("lrclib", [LyricLine(11, 12, "x")]))
    assert stage.get_lyrics("auto", folder, "T", "A").source == "lrclib"
    monkeypatch.setattr(lrclib, "fetch", lambda t, a, **k: None)
    monkeypatch.setattr(stage, "_whisper", lambda f, s, size: Lyrics("whisper:small", [LyricLine(11, 12, "y")]))
    assert stage.get_lyrics("auto", folder, "T", "A").source == "whisper:small"


def test_auto_without_any_source_gives_none(folder, monkeypatch):
    def unavailable(*a):
        raise LyricsError("no faster-whisper")

    monkeypatch.setattr(stage, "_whisper", unavailable)
    assert stage.get_lyrics("auto", folder) is None
    assert stage.attach(folder, None)["lyrics_source"] == "none"


def test_whisper_lines_are_moved_to_song_time(folder, monkeypatch):
    from vinylverse.lyrics import whisper

    monkeypatch.setattr(whisper, "transcribe", lambda path, model_size: Lyrics("whisper:" + model_size,
                                                                                [LyricLine(0.5, 2.0, "heard")]))
    lyrics = stage.get_lyrics("whisper:base", folder)
    assert lyrics.lines[0].start == 10.5 and lyrics.source == "whisper:base"


def test_unknown_source(folder):
    with pytest.raises(LyricsError, match="unknown lyrics source"):
        stage.get_lyrics("genius", folder)


def test_brief_lists_the_lines_sung_in_the_clip(folder, tmp_path):
    from vinylverse.director.brief import SongInfo, make_brief

    lrc = tmp_path / "song.lrc"
    lrc.write_text("[00:11.00] during the clip")
    timing = stage.attach(folder, stage.get_lyrics(f"file:{lrc}", folder))
    assert "1.00 s  during the clip" in make_brief(timing, SongInfo())


def test_lyrics_command_and_director_pick_up_lyrics_txt(folder, tmp_path, capsys):
    from vinylverse.cli import _song_info, build_parser

    lrc = tmp_path / "song.lrc"
    lrc.write_text("[00:11.00] during the clip")
    assert main(["lyrics", str(folder), "--source", f"file:{lrc}"]) == 0
    assert "1 lines sung during the clip" in capsys.readouterr().out
    args = build_parser().parse_args(["direct", str(folder)])
    assert "during the clip" in _song_info(args, folder).lyrics
