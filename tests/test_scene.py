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


def test_spin_moves_only_the_label(grid):
    a, b = turntable_room(grid, spin=0.0), turntable_room(grid, spin=1.0)
    changed = np.abs(a.lum - b.lum) > 1e-4
    assert changed.any()
    # Every changed cell lies on the record label.
    cx, cy = room_module.PLINTH
    rx, ry = room_module.RECORD
    pu, pv = grid.u - cx, (grid.v - cy) / room_module.SQUASH
    r = np.hypot(pu - rx, pv - ry)
    assert np.all(r[changed] < room_module.LABEL_R + 0.02)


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
