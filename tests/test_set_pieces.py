import numpy as np
import pytest

from test_clock import SHEET
from vinylverse.clock import Clock
from vinylverse.render import FrameSpec, Grid
from vinylverse.scenes import load_scene, render_spec


@pytest.fixture
def clock():
    return Clock.from_dict(SHEET)  # 4 s, drop at 2.0


@pytest.fixture(scope="module")
def grid():
    return Grid(FrameSpec().scaled(0.5))


def frame(grid, clock, src, t):
    return render_spec(grid, load_scene(src, clock), clock, t)


def changed(a, b):
    return float(np.abs(a.lum - b.lum).mean() + np.abs(a.color - b.color).mean())


BASE = 'template("snow_diorama")\n'


def test_snow_cover_grows_then_melts(clock, grid):
    src = BASE + "snow_cover(start=0, full=2)\nmelt(start=3, end=4)"
    bare = frame(grid, clock, BASE, 1.0)
    half, full, gone = (frame(grid, clock, src, t) for t in (1.0, 2.5, 4.0))
    white = lambda c: float((c.color.min(axis=2) > 0.85).mean())  # noqa: E731
    assert white(bare) < white(half) < white(full)
    assert white(gone) < white(full) * 0.5


def test_snowfall_only_in_its_window(clock, grid):
    src = BASE + "snowfall(density=1, start=1, end=3)"
    assert changed(frame(grid, clock, BASE, 0.5), frame(grid, clock, src, 0.5)) == 0
    assert changed(frame(grid, clock, BASE, 2.0), frame(grid, clock, src, 2.0)) > 0.005


@pytest.mark.parametrize("line", ["trees(count=5)", "lamp_post(on=1)", "figure(appear=1, pose=\"lying\")",
                                  "figure(appear=1)"])
def test_objects_appear_on_the_record(clock, grid, line):
    assert changed(frame(grid, clock, BASE, 1.5), frame(grid, clock, BASE + line, 1.5)) > 0.001


def test_lamp_post_lights_up(clock, grid):
    src = BASE + "lamp_post(on=2)"
    before, after = frame(grid, clock, src, 1.9), frame(grid, clock, src, 2.4)
    assert after.lum.sum() > before.lum.sum()


def test_figure_appears_at_its_time(clock, grid):
    src = BASE + "figure(appear=2)"
    assert changed(frame(grid, clock, BASE, 1.9), frame(grid, clock, src, 1.9)) == 0
    assert changed(frame(grid, clock, BASE, 2.5), frame(grid, clock, src, 2.5)) > 0.0005
