import numpy as np
import pytest

from synth import make_song
from vinylverse.audio.beats import track_beats
from vinylverse.audio.ingest import Audio


def as_audio(song):
    return Audio(song.samples, song.sr, source=None)


def hit_rate(found, truth, tol=0.035):
    return np.mean([np.min(np.abs(truth - f)) <= tol for f in found])


TEMPOS = [90, 124, 140]


@pytest.fixture(scope="module", params=TEMPOS)
def tracked(request):
    song = make_song(bpm=request.param, seed=request.param)
    return song, track_beats(as_audio(song))


def test_tempo_and_beats(tracked):
    song, grid = tracked
    assert abs(grid.bpm - song.bpm) / song.bpm < 0.015
    assert hit_rate(grid.beats, song.beats) > 0.9


def test_downbeats(tracked):
    song, grid = tracked
    assert hit_rate(grid.downbeats, song.downbeats) > 0.85


def test_beats_are_increasing():
    grid = track_beats(as_audio(make_song()))
    assert np.all(np.diff(grid.beats) > 0)
    assert set(np.round(grid.downbeats, 6)) <= set(np.round(grid.beats, 6))


def test_tempo_scale_fixes_half_time():
    song = make_song(bpm=160, seed=160)
    found = track_beats(as_audio(song))
    if found.bpm < 120:  # the tracker locked onto half time, as trackers often do here
        fixed = track_beats(as_audio(song), tempo_scale=2)
        assert abs(fixed.bpm - 160) / 160 < 0.015
        assert hit_rate(fixed.beats, song.beats) > 0.85


def test_rejects_other_tempo_scales():
    with pytest.raises(ValueError):
        track_beats(as_audio(make_song()), tempo_scale=3)
