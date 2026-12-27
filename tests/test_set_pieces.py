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


LIQUID = 'template("liquid_groove")\n'


def test_ball_falls_into_view_and_lands(clock, grid):
    from vinylverse.scenes.liquid import FALL_SECONDS

    src = LIQUID + "ball(land=2)"
    assert changed(frame(grid, clock, LIQUID, 2 - FALL_SECONDS - 0.1), frame(grid, clock, src, 2 - FALL_SECONDS - 0.1)) == 0
    falling = frame(grid, clock, src, 1.7)
    landed = frame(grid, clock, src, 2.6)
    assert changed(frame(grid, clock, LIQUID, 1.7), falling) > 0.0005
    assert changed(falling, landed) > 0.0005


def test_ball_splash_lights_rings_on_the_record(clock, grid):
    src = LIQUID + "ball(land=2)"
    gain = frame(grid, clock, src, 2.15).lum - frame(grid, clock, LIQUID, 2.15).lum
    assert (gain > 0.05).sum() > 20  # a ring of brighter cells around the impact


def test_streak_grows_along_the_groove(clock, grid):
    src = LIQUID + 'streak(start=1, color="cyan")'
    sizes = [(np.abs(frame(grid, clock, src, t).color - frame(grid, clock, LIQUID, t).color).sum(-1) > 0.3).sum()
             for t in (0.9, 1.5, 3.0)]
    assert sizes[0] == 0 and sizes[1] < sizes[2]


BLOOM = 'template("bloom")\n'


def red(c):
    return float(((c.color[..., 0] - c.color[..., 2]) > 0.45).mean())


def test_rose_grows_and_opens(clock, grid):
    src = BLOOM + "rose(bud=0.5, bloom=3)"
    sizes = [red(frame(grid, clock, src, t)) - red(frame(grid, clock, BLOOM, t)) for t in (0.4, 2.0, 3.5)]
    assert sizes[0] == pytest.approx(0, abs=1e-6)
    assert sizes[1] < sizes[2]


def test_petals_fall_one_per_beat(clock, grid):
    from vinylverse.scenes.bloom import FALL_SECONDS

    src = BLOOM + "spin()\nrose(bud=0, bloom=1)\npetals(start=1.5, count=4)"
    base = BLOOM + "spin()\nrose(bud=0, bloom=1)"
    assert changed(frame(grid, clock, base, 1.4), frame(grid, clock, src, 1.4)) == 0
    early = changed(frame(grid, clock, base, 1.6), frame(grid, clock, src, 1.6))
    later = changed(frame(grid, clock, base, 1.5 + FALL_SECONDS + 1.6), frame(grid, clock, src, 1.5 + FALL_SECONDS + 1.6))
    assert 0 < early < later


def test_every_catalog_block_is_drawn():
    from vinylverse.lang.catalog import BLOCKS
    from vinylverse.scenes.scripted import CORE, SET_PIECES

    assert set(BLOCKS) == CORE | set(SET_PIECES)
