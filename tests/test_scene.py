import importlib

import numpy as np
import pytest

from vinylverse.render import FrameSpec, Grid
from vinylverse.scenes import turntable_room
# The package re-exports the function under the module's name, so load the module itself.
room_module = importlib.import_module("vinylverse.scenes.turntable_room")


@pytest.fixture(scope="module")
def grid():
    return Grid(FrameSpec().scaled(0.5))


def test_fields_are_in_range(grid):
    c = turntable_room(grid)
    assert c.lum.shape == grid.shape
    assert 0.0 <= c.lum.min() and c.lum.max() <= 1.0
    assert 0.0 <= c.color.min() and c.color.max() <= 1.0


def test_scene_is_deterministic(grid):
    a, b = turntable_room(grid, spin=0.7), turntable_room(grid, spin=0.7)
    assert np.array_equal(a.lum, b.lum) and np.array_equal(a.color, b.color)


def test_spin_only_changes_the_record(grid):
    a, b = turntable_room(grid, spin=0.0), turntable_room(grid, spin=1.0)
    changed = np.abs(a.lum - b.lum) > 1e-4
    assert changed.any()
    # Every changed cell lies on the record.
    cx, cy = room_module.PLINTH
    rx, ry = room_module.RECORD
    pu, pv = grid.u - cx, (grid.v - cy) / room_module.SQUASH
    r = np.hypot(pu - rx, pv - ry)
    assert np.all(r[changed] < room_module.RECORD_R + 0.01)


def test_label_is_the_warmest_part_of_the_record(grid):
    c = turntable_room(grid)
    cx, cy = room_module.PLINTH
    rx, ry = room_module.RECORD
    pu, pv = grid.u - cx, (grid.v - cy) / room_module.SQUASH
    r = np.hypot(pu - rx, pv - ry)
    label = r < room_module.LABEL_R * 0.8
    vinyl = (r > room_module.LABEL_R * 1.5) & (r < room_module.RECORD_R * 0.9)
    warm = c.color[..., 0] - c.color[..., 2]
    assert warm[label].mean() > warm[vinyl].mean() + 0.3


def test_spin_at_33_rpm():
    from vinylverse.scenes.turntable_room import spin_at

    assert spin_at(0.0) == 0.0
    assert spin_at(1.8) == pytest.approx(2 * np.pi, rel=1e-6)  # one turn every 1.8 s


def test_rotation_is_visible_beyond_the_label(grid):
    a, b = turntable_room(grid, spin=0.0), turntable_room(grid, spin=0.6)
    cx, cy = room_module.PLINTH
    rx, ry = room_module.RECORD
    pu, pv = grid.u - cx, (grid.v - cy) / room_module.SQUASH
    r = np.hypot(pu - rx, pv - ry)
    vinyl = (r > room_module.LABEL_R * 1.5) & (r < room_module.RECORD_R * 0.95)
    assert (np.abs(a.lum - b.lum)[vinyl] > 0.02).mean() > 0.2


def test_cached_backdrop_matches_a_fresh_paint(grid):
    room_module._BACKDROPS.clear()
    fresh = turntable_room(grid, spin=0.3)
    cached = turntable_room(grid, spin=0.3)
    assert np.array_equal(fresh.lum, cached.lum) and np.array_equal(fresh.color, cached.color)
    # Painting on a frame must not leak into the cache.
    cached.lum[:] = 0
    assert np.array_equal(turntable_room(grid, spin=0.3).lum, fresh.lum)


def test_layers_are_called_with_the_record_view(grid):
    seen = {}

    def on_record(c, view):
        seen["record"] = view
        x, y = view.at(0.2, 0.0)
        assert -0.5 < x < 0.5

    def in_room(c, g):
        seen["room"] = g

    turntable_room(grid, spin=0.5, on_record=[on_record], in_room=[in_room])
    assert seen["record"].spin == 0.5 and seen["room"] is grid


def test_points_on_the_record_turn_with_it(grid):
    views = []
    turntable_room(grid, spin=0.0, on_record=[lambda c, v: views.append(v)])
    turntable_room(grid, spin=np.pi, on_record=[lambda c, v: views.append(v)])
    a, b = views[0].at(0.2, 0.0), views[1].at(0.2, 0.0)
    assert a[0] > b[0]  # half a turn moves the spot from the right side to the left
