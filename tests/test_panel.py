import numpy as np
import pytest

from test_clock import SHEET
from vinylverse.clock import Clock
from vinylverse.panel import CodePanel, _highlight
from vinylverse.scenes import example, load_scene


@pytest.fixture
def clock():
    return Clock.from_dict(SHEET)


@pytest.fixture
def panel(clock):
    spec = load_scene(example("last_snow"), clock)
    return CodePanel(spec, clock, 540, 320)


def test_highlight_keeps_every_character():
    src = example("last_snow")
    runs = _highlight(src)
    assert ["".join(r.text for r in line) for line in runs] == src.splitlines()
    kinds = {r.kind for line in runs for r in line}
    assert {"block", "time", "string", "number", "doc"} <= kinds


def test_highlight_survives_broken_code():
    assert "".join(r.text for r in _highlight('flash(at="unclosed')[0]) == 'flash(at="unclosed'


def test_typing_progresses_and_finishes(panel, clock):
    assert panel.typed(0) == 0
    assert 0 < panel.typed(clock.duration * 0.4) < panel.total
    assert panel.typed(clock.duration) == panel.total


def test_lines_light_up_at_their_moment(panel, clock):
    flash_line = panel.spec.get("flash").line
    assert flash_line in panel.active_lines(clock.drop + 0.1)
    assert flash_line not in panel.active_lines(clock.drop - 0.5)


def test_status_counts_bars_and_beats(panel):
    assert "bar  2   beat 1" in panel.status(2.05)
    assert "bar  1   beat 3" in panel.status(1.05)
    assert "120 BPM" in panel.status(0.0)


def test_render_size_and_progress(panel, clock):
    empty, half, full = (panel.render(t) for t in (0.0, clock.duration * 0.4, clock.duration))
    assert empty.shape == (320, 540, 3) and empty.dtype == np.uint8
    ink = [int((img > 100).sum()) for img in (empty, half, full)]
    assert ink[0] < ink[1] < ink[2]


def test_every_timed_line_is_typed_before_its_moment(clock):
    for name in ("last_snow", "let_it_ripple", "bloom", "classic"):
        spec = load_scene(example(name), clock)
        p = CodePanel(spec, clock, 540, 320)
        lines = spec.source.splitlines()
        for e in spec.effects:
            window = e.window(clock.duration)
            if not window:
                continue
            done = sum(len(line) + 1 for line in lines[: e.line])
            earliest = done / p.cps  # can't type faster than this
            when = max(window[0], earliest)
            assert p.typed(when + 1e-6) >= done - 1, (name, e.name)


def test_untyped_lines_stay_dark(panel):
    img = panel.render(0.05)
    lower = img[panel.height // 2:]
    assert lower.max() <= 40  # nothing below the first lines yet, not even line numbers
