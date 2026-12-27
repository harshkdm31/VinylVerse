import pytest

from test_clock import SHEET
from vinylverse.clock import Clock
from vinylverse.lang.check import ScriptError
from vinylverse.lang.run import build_spec, drop_time


@pytest.fixture
def clock():
    return Clock.from_dict(SHEET)  # 4 s, 120 BPM, drop at 2.0, sections A (0-2) and B (2-4)


def errors(src, clock):
    with pytest.raises(ScriptError) as exc:
        build_spec(src, clock)
    return [str(p) for p in exc.value.problems]


def test_resolves_times(clock):
    spec = build_spec('''"""Test scene."""
template("snow_diorama")
chorus = section("B").start
flash(at=drop - beats(2))
lamp_post(on=chorus + 0.25)
melt(start=bar(2), end=end)
snow_cover(full=beat(3) * 2)
''', clock)
    assert spec.title == "Test scene."
    assert spec.template == "snow_diorama" and spec.palette == "winter"
    assert spec.get("flash").params["at"] == pytest.approx(1.0)
    assert spec.get("lamp_post").params["on"] == pytest.approx(2.25)
    assert spec.get("melt").params == {"start": 2.0, "end": 4.0}
    assert spec.get("snow_cover").params == {"start": 0.0, "full": 2.0}
    assert spec.get("flash").line == 4


def test_defaults_and_positional_values(clock):
    spec = build_spec('template("bloom", "neon")\nripples("downbeats")\nsnowfall()', clock)
    assert spec.palette == "neon"
    assert spec.get("ripples").params == {"on": "downbeats", "strength": 1.0}
    assert spec.get("snowfall").params == {"density": 0.5, "start": 0.0, "end": 4.0}


def test_times_are_clamped_to_the_clip(clock):
    spec = build_spec('template("bloom")\nflash(at=end + bars(2))\npetals(start=-3)', clock)
    assert spec.get("flash").params["at"] == 4.0
    assert spec.get("petals").params["start"] == 0.0


def test_flash_may_repeat_but_spin_may_not(clock):
    spec = build_spec('template("bloom")\nflash(at=1)\nflash(at=2)', clock)
    assert len(spec.all("flash")) == 2
    assert any("only be called once" in e for e in errors('template("bloom")\nspin()\nspin()', clock))


@pytest.mark.parametrize("src, words", [
    ('spin()', "start the script with template"),
    ('template("bloom")\ntemplate("bloom")', "only be called once"),
    ('template("castle")', "must be one of"),
    ('template("bloom")\nflash()', "needs at="),
    ('template("bloom")\nflash(when=2)', "has no 'when'"),
    ('template("bloom")\nripples(strength=9)', "between 0 and 2"),
    ('template("bloom")\ntrees(count=2.5)', "whole number"),
    ('template("bloom")\nflash(at="soon")', "must be a number"),
    ('template("bloom")\nflash(at=beat(0))', "counts from 1"),
    ('template("bloom")\nflash(at=section("Z").start)', "no section 'Z'"),
    ('template("bloom")\nflash(at=1 / 0)', "division by zero"),
    ('', "needs template"),
])
def test_errors(clock, src, words):
    found = errors(src, clock)
    assert any(words in e for e in found), found


def test_drop_fallback_is_a_bar_line(clock):
    clock.drop = None
    assert drop_time(clock) in set(clock.downbeats)
