import json

import numpy as np
import pytest

from synth import make_song, write_wav
from vinylverse.audio.timing import analyse
from vinylverse.cli import main


@pytest.fixture(scope="module")
def song_file(tmp_path_factory):
    song = make_song(bpm=124, seed=11)
    return song, write_wav(song, tmp_path_factory.mktemp("audio") / "song.wav")


@pytest.fixture(scope="module")
def analysed(song_file):
    song, path = song_file
    return song, *analyse(path)


def test_segment_length_and_bar_alignment(analysed):
    song, timing, _ = analysed
    seg = timing["segment"]
    assert 15 <= seg["duration"] <= 30
    bar = 4 * 60 / song.bpm
    for edge in (seg["start"], seg["end"]):
        assert np.min(np.abs(song.downbeats - edge)) < 0.05 or abs(edge - song.duration) < bar


def test_segment_contains_a_drop_after_a_build_up(analysed):
    song, timing, _ = analysed
    assert timing["drop"] is not None
    bar = 4 * 60 / song.bpm
    assert 2 * bar - 0.05 <= timing["drop"] <= 6 * bar + 0.05
    absolute = timing["segment"]["start"] + timing["drop"]
    assert min(abs(absolute - song.section_starts[3]), abs(absolute - song.section_starts[5])) < 0.1


def test_times_are_relative_to_the_segment(analysed):
    _, timing, clip = analysed
    dur = timing["segment"]["duration"]
    assert all(0 <= b < dur for b in timing["beats"])
    assert set(timing["downbeats"]) <= set(timing["beats"])
    assert abs(clip.duration - dur) < 0.01
    assert abs(len(timing["energy"]) - dur * timing["fps"]) <= 1
    assert timing["sections"][0]["start"] == 0.0


def test_sheet_is_plain_json(analysed):
    _, timing, _ = analysed
    again = json.loads(json.dumps(timing))
    assert again == timing
    assert again["version"] == 1 and again["lyrics"] == []


def test_user_window_is_snapped_to_bars(song_file):
    song, path = song_file
    timing, _ = analyse(path, start=10.3, end=31.0)
    seg = timing["segment"]
    assert np.min(np.abs(song.downbeats - seg["start"])) < 0.05
    assert "user" in seg["reason"]


def test_analyze_command(song_file, tmp_path):
    _, path = song_file
    assert main(["analyze", str(path), "-o", str(tmp_path)]) == 0
    timing = json.loads((tmp_path / "timing.json").read_text())
    assert timing["bpm"] > 0
    assert (tmp_path / "segment.wav").stat().st_size > 0


def test_analyze_command_reports_bad_input(tmp_path, capsys):
    bad = tmp_path / "notes.txt"
    bad.write_text("not audio")
    assert main(["analyze", str(bad), "-o", str(tmp_path)]) == 1
    assert "unsupported" in capsys.readouterr().err
