import json

import pytest

from vinylverse.clock import Clock

SHEET = {
    "segment": {"start": 10.0, "end": 14.0, "duration": 4.0, "reason": "test"},
    "bpm": 120.0,
    "beats": [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5],
    "downbeats": [0.0, 2.0],
    "drop": 2.0,
    "sections": [{"label": "A", "start": 0.0, "end": 2.0, "energy": 0.4},
                 {"label": "B", "start": 2.0, "end": 4.0, "energy": 0.9}],
    "fps": 10.0,
    "energy": [i / 39 for i in range(40)],
    "bands": {"low": [0.5] * 40},
}


@pytest.fixture
def clock():
    return Clock.from_dict(SHEET)


def test_frames(clock):
    assert clock.n_frames == 40
    assert clock.frame_time(15) == 1.5


def test_beat_helpers(clock):
    assert clock.period == 0.5
    assert clock.last_beat(1.2) == 1.0
    assert clock.since_beat(1.2) == pytest.approx(0.2)
    assert clock.beat_phase(1.25) == pytest.approx(0.5)
    assert clock.beat_index(1.2) == 3
    assert clock.last_beat(2.7, "downbeats") == 2.0


def test_pulse_peaks_on_the_beat(clock):
    assert clock.pulse(1.0) == pytest.approx(1.0)
    assert clock.pulse(1.0) > clock.pulse(1.1) > clock.pulse(1.4)


def test_energy_is_interpolated(clock):
    assert clock.energy_at(0.0) == pytest.approx(0.0)
    assert clock.energy_at(3.9) == pytest.approx(1.0)
    assert 0.0 < clock.energy_at(1.95) < 1.0
    assert clock.band_at("low", 1.0) == 0.5
    assert clock.band_at("missing", 3.9) == pytest.approx(1.0)  # falls back to energy


def test_sections_and_drop(clock):
    assert clock.section_at(1.0)["label"] == "A"
    assert clock.section_at(3.0)["label"] == "B"
    assert clock.since_drop(1.0) is None
    assert clock.since_drop(2.5) == pytest.approx(0.5)


def test_load_from_file(tmp_path):
    p = tmp_path / "timing.json"
    p.write_text(json.dumps(SHEET))
    assert Clock.load(p).bpm == 120.0
