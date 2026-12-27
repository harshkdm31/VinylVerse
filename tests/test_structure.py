import numpy as np
import pytest

from synth import make_song
from vinylverse.audio.beats import track_beats
from vinylverse.audio.energy import energy_curves
from vinylverse.audio.ingest import Audio
from vinylverse.audio.structure import analyse_structure


@pytest.fixture(scope="module", params=[100, 128])
def analysed(request):
    song = make_song(bpm=request.param, seed=request.param + 1)
    audio = Audio(song.samples, song.sr, None)
    grid = track_beats(audio)
    return song, analyse_structure(audio, grid, energy_curves(audio))


def test_finds_the_section_boundaries(analysed):
    song, s = analysed
    beat = 60 / song.bpm
    found = np.array([sec.start for sec in s.sections[1:]])
    for true in song.section_starts[1:]:
        assert np.min(np.abs(found - true)) <= beat * 1.1, f"missed boundary at {true:.2f}s"
    assert len(found) <= len(song.section_starts)  # no more than one false split


def test_sections_tile_the_song(analysed):
    song, s = analysed
    assert s.sections[0].start == 0.0
    assert abs(s.sections[-1].end - song.duration) < 1e-6
    for a, b in zip(s.sections[:-1], s.sections[1:]):
        assert a.end == b.start


def test_repeated_drops_share_a_label(analysed):
    song, s = analysed
    def label_at(t):
        return next(sec.label for sec in s.sections if sec.start <= t + 0.1 < sec.end)
    first, second = song.section_starts[3], song.section_starts[5]
    assert label_at(first + 1) == label_at(second + 1)
    assert label_at(first + 1) != label_at(song.section_starts[0] + 1)


def test_finds_both_drops(analysed):
    song, s = analysed
    beat = 60 / song.bpm
    for true in (song.section_starts[3], song.section_starts[5]):
        assert any(abs(d - true) <= beat * 1.1 for d in s.drops), f"missed drop at {true:.2f}s"
    assert s.drop in s.drops


def test_flat_song_has_no_drop():
    from synth import Section

    flat = make_song(bpm=120, sections=[Section("loop", 24, 0.7, "A")], drop_section=None)
    audio = Audio(flat.samples, flat.sr, None)
    s = analyse_structure(audio, track_beats(audio), energy_curves(audio))
    assert s.drop is None
