import numpy as np
import pytest

from synth import make_song
from vinylverse.audio.energy import energy_curves
from vinylverse.audio.ingest import Audio


@pytest.fixture(scope="module")
def song_and_curves():
    song = make_song(bpm=120, seed=5)
    return song, energy_curves(Audio(song.samples, song.sr, None), fps=30)


def test_one_value_per_video_frame(song_and_curves):
    song, c = song_and_curves
    assert abs(len(c) - song.duration * 30) <= 1
    for name in ("energy", "low", "mid", "high"):
        curve = getattr(c, name)
        assert len(curve) == len(c)
        assert curve.min() >= 0.0 and curve.max() <= 1.0


def test_drop_is_louder_than_intro(song_and_curves):
    song, c = song_and_curves
    s = song.section_starts
    assert c.window_mean(s[3], s[4]) > c.window_mean(s[0], s[1]) + 0.25


def test_low_band_pulses_on_the_kick(song_and_curves):
    song, c = song_and_curves
    # During the drop the kick hits every beat: bass energy just after a beat
    # beats bass energy at the off-beat 8th.
    drop_beats = song.beats[(song.beats >= song.section_starts[3]) & (song.beats < song.section_starts[4])]
    on = np.mean([c.low[int((b + 0.02) * 30)] for b in drop_beats])
    off = np.mean([c.low[int((b + 0.25 + 0.12) * 30)] for b in drop_beats])
    assert on > off
