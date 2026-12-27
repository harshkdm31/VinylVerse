import numpy as np

from synth import edm_structure, make_song


def test_song_timing_is_consistent():
    song = make_song(bpm=120)
    bars = sum(s.bars for s in edm_structure())
    assert len(song.beats) == bars * 4
    assert len(song.downbeats) == bars
    assert np.allclose(np.diff(song.beats), 0.5)
    assert song.drop == song.section_starts[3]


def test_loud_sections_are_louder():
    song = make_song(bpm=120)
    sr = song.sr

    def rms(a, b):
        seg = song.samples[int(a * sr):int(b * sr)]
        return float(np.sqrt(np.mean(seg ** 2)))

    s = song.section_starts
    assert rms(s[3], s[4]) > 2 * rms(s[0], s[1])  # drop vs intro


def test_same_seed_same_audio():
    assert np.array_equal(make_song(seed=3).samples, make_song(seed=3).samples)
