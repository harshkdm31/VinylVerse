import numpy as np
import pytest

from test_clock import SHEET
from vinylverse.clock import Clock
from vinylverse.lang.check import ScriptError
from vinylverse.render import FrameSpec, Grid
from vinylverse.scenes import example, load_scene, render_spec, scripted
from vinylverse.scenes.scripted import EXAMPLES, flash_at


@pytest.fixture
def clock():
    return Clock.from_dict(SHEET)


@pytest.fixture(scope="module")
def grid():
    return Grid(FrameSpec().scaled(0.25))


def test_every_example_is_a_valid_script(clock):
    names = sorted(p.stem for p in EXAMPLES.glob("*.py"))
    assert "classic" in names
    for name in names:
        load_scene(example(name), clock)


def test_unknown_example():
    with pytest.raises(ValueError, match="available"):
        example("nope")


def test_minimal_script_renders_a_still_record(clock, grid):
    spec = load_scene('template("turntable_room")', clock)
    a, b = render_spec(grid, spec, clock, 0.0), render_spec(grid, spec, clock, 1.3)
    assert np.array_equal(a.lum, b.lum)  # no spin, no ripples, no lamp changes


def test_spin_and_ripples_make_frames_change(clock, grid):
    spec = load_scene(example("classic"), clock)
    scene = scripted(spec)
    assert not np.array_equal(scene(grid, clock, 1.0).lum, scene(grid, clock, 1.2).lum)


def test_palette_follows_the_template(clock, grid):
    night = render_spec(grid, load_scene('template("turntable_room")', clock), clock, 0)
    winter = render_spec(grid, load_scene('template("snow_diorama")', clock), clock, 0)
    assert not np.allclose(night.color, winter.color)


def test_flashes_add_up_and_cap(clock):
    spec = load_scene('template("bloom")\nflash(at=1)\nflash(at=1, strength=2)', clock)
    assert flash_at(spec.all("flash"), 0.9) == 0.0
    assert flash_at(spec.all("flash"), 1.0) == 1.0


def test_liquid_widens_ripples(clock, grid):
    dry = load_scene('template("liquid_groove")\nripples()', clock)
    wet = load_scene('template("liquid_groove")\nripples()\nliquid(strength=2)', clock)
    t = 2.12  # just after the drop
    diff = np.abs(render_spec(grid, dry, clock, t).lum - render_spec(grid, wet, clock, t).lum)
    assert diff.mean() > 0.002


def test_bad_script_raises(clock):
    with pytest.raises(ScriptError):
        load_scene('template("bloom")\nflash(at=nowhere)', clock)
