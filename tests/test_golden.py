"""Golden renders: quarter-size frames of the base room and of every example scene.

Any change that alters the look fails these tests on purpose. If the change
is intended, regenerate the golden images and review them in the PR:

    VINYLVERSE_UPDATE_GOLDEN=1 pytest tests/test_golden.py
"""

import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from test_clock import SHEET
from vinylverse.cli import render_still
from vinylverse.clock import Clock
from vinylverse.glyphs import GlyphAtlas
from vinylverse.panel import CodePanel
from vinylverse.render import FrameSpec, Grid, panel_size, render_frame
from vinylverse.scenes import example, load_scene, render_spec
from vinylverse.scenes.palettes import palette

GOLDEN_DIR = Path(__file__).parent / "golden"
SCALE = 0.25
# Two checks: a small average drift catches global changes (colour, glow),
# and a cap on strongly changed pixels catches local ones (a moved part).
# Both leave room for tiny font-rasteriser differences between machines.
MAX_MEAN_DIFF = 0.75
MAX_CHANGED_SHARE = 0.002  # 0.2% of pixels
CHANGED_LEVEL = 48

# Example scene -> the moment of the 4 s test clip to freeze (the drop is at 2.0 s).
SCENES = {"classic": 2.1, "last_snow": 3.0, "let_it_ripple": 2.3, "bloom": 3.6}


def compare(name: str, frame: np.ndarray) -> None:
    path = GOLDEN_DIR / f"{name}.png"
    if os.environ.get("VINYLVERSE_UPDATE_GOLDEN"):
        GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(path), cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
        pytest.skip(f"golden image {path.name} regenerated")
    assert path.exists(), f"golden image {path.name} missing; see the module docstring"
    golden = cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2RGB)
    assert golden.shape == frame.shape
    diff = np.abs(golden.astype(np.int16) - frame.astype(np.int16))
    mean = diff.mean()
    changed = (diff.max(axis=2) > CHANGED_LEVEL).mean()
    assert mean <= MAX_MEAN_DIFF, f"{name}: render drifted from golden (mean diff {mean:.2f})"
    assert changed <= MAX_CHANGED_SHARE, f"{name}: {changed:.2%} of pixels changed strongly"


def test_turntable_room_matches_golden():
    compare("turntable_room_quarter", render_still(spin=0.4, scale=SCALE))


@pytest.mark.parametrize("name", sorted(SCENES))
def test_example_scene_matches_golden(name):
    clock = Clock.from_dict(SHEET)
    spec = FrameSpec().scaled(SCALE)
    scene = load_scene(example(name), clock)
    t = SCENES[name]
    canvas = render_spec(Grid(spec), scene, clock, t)
    panel = CodePanel(scene, clock, *panel_size(spec), accent=palette(scene.palette).ripple, name=f"{name}.py")
    frame = render_frame(canvas.lum, canvas.color, GlyphAtlas.build(spec.cell_w, spec.cell_h), spec,
                         panel=panel.render(t))
    compare(name, frame)
