import numpy as np
import pytest

from test_clock import SHEET
from vinylverse.clock import Clock
from vinylverse.render import FrameSpec, Grid
from vinylverse.scenes import beat_vinyl, ripples_at
from vinylverse.scenes.turntable_room import LABEL_R, RECORD_R


@pytest.fixture
def clock():
    return Clock.from_dict(SHEET)


def test_a_ripple_starts_at_the_label_on_each_beat(clock):
    rings = ripples_at(clock, 1.0)  # exactly on a beat
    assert any(abs(r - LABEL_R) < 1e-6 for r, _ in rings)


def test_ripples_travel_outward_and_fade(clock):
    (r1, s1), = [x for x in ripples_at(clock, 0.1)]
    (r2, s2), = [x for x in ripples_at(clock, 0.3)]
    assert r2 > r1 and s2 < s1
    assert all(r <= RECORD_R + 1e-6 for r, _ in ripples_at(clock, 3.9))


def test_drop_ripple_is_strongest(clock):
    at_drop = max(s for _, s in ripples_at(clock, 2.0))
    before = max(s for _, s in ripples_at(clock, 1.5))
    assert at_drop > before * 1.5


def test_frames_differ_on_and_off_the_beat(clock):
    grid = Grid(FrameSpec().scaled(0.5))
    on = beat_vinyl(grid, clock, 2.0)
    off = beat_vinyl(grid, clock, 2.0 + 0.45)
    assert np.abs(on.lum - off.lum).mean() > 0.005


def test_lamp_kicks_on_the_beat(clock):
    from vinylverse.scenes.beat_vinyl import lamp_at

    assert lamp_at(clock, 1.0) > lamp_at(clock, 1.4)


def test_flash_only_after_the_drop(clock):
    from vinylverse.scenes.beat_vinyl import flash_at

    assert flash_at(clock, 1.9) == 0.0
    assert flash_at(clock, 2.0) == pytest.approx(1.0)
    assert flash_at(clock, 3.0) < 0.05


def test_flash_brightens_the_room(clock):
    grid = Grid(FrameSpec().scaled(0.5))
    before = beat_vinyl(grid, clock, 1.99)
    at = beat_vinyl(grid, clock, 2.0)
    assert at.lum.mean() > before.lum.mean() + 0.03
