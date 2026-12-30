import pytest

from synth import make_song, write_wav
from vinylverse.audio.segment import Anchor
from vinylverse.audio.timing import analyse

@pytest.fixture(scope="module")
def song_file(tmp_path_factory):
    song = make_song(bpm=124, seed=3)
    return write_wav(song, tmp_path_factory.mktemp("s") / "song.wav"), song


def test_without_anchors_the_drop_wins(song_file):
    path, song = song_file
    timing, _ = analyse(path)
    assert "drop" in timing["segment"]["reason"]


def test_a_hook_anchor_beats_the_drop(song_file):
    path, song = song_file
    verse = song.section_starts[1]
    timing, clip = analyse(path, anchors=[Anchor(verse + 0.4, "hook 'snow keeps falling' (3 times)")])
    seg = timing["segment"]
    assert abs(seg["start"] - verse) < 0.06  # the bar line at or just before the hook
    assert seg["reason"].startswith("hook 'snow keeps falling' (3 times) at 0:")
    assert 15 <= seg["end"] - seg["start"] <= 30


def test_anchors_outside_any_window_change_nothing(song_file):
    path, song = song_file
    plain, _ = analyse(path)
    timing, _ = analyse(path, anchors=[Anchor(song.duration + 5, "hook")])
    assert timing["segment"] == plain["segment"]


def test_a_known_sound_start_opens_the_segment(song_file):
    path, song = song_file
    t = song.section_starts[3] + 0.7  # inside the drop's first bar
    seg = analyse(path, sound_start=t)[0]["segment"]
    assert abs(seg["start"] - song.section_starts[3]) < 0.06 and seg["reason"].startswith("trending sound starts at")
    late = analyse(path, sound_start=song.duration - 3)[0]["segment"]  # too late for a full window: pulled back
    assert late["end"] <= song.duration + 0.05 and late["end"] - late["start"] >= 15
    with pytest.raises(ValueError, match="outside the song"):
        analyse(path, sound_start=song.duration + 10)
