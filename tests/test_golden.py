"""Golden render: a quarter-size still of the turntable room.

Any change that alters the look fails this test on purpose. If the change
is intended, regenerate the golden image and review it in the PR:

    VINYLVERSE_UPDATE_GOLDEN=1 pytest tests/test_golden.py
"""

import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from vinylverse.cli import render_still

GOLDEN = Path(__file__).parent / "golden" / "turntable_room_quarter.png"
SCALE, SPIN = 0.25, 0.4
# Two checks: a small average drift catches global changes (colour, glow),
# and a cap on strongly changed pixels catches local ones (a moved part).
# Both leave room for tiny font-rasteriser differences between machines.
MAX_MEAN_DIFF = 0.75
MAX_CHANGED_SHARE = 0.002  # 0.2% of pixels
CHANGED_LEVEL = 48


def test_turntable_room_matches_golden():
    frame = render_still(spin=SPIN, scale=SCALE)
    if os.environ.get("VINYLVERSE_UPDATE_GOLDEN"):
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(GOLDEN), cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
        pytest.skip("golden image regenerated")
    assert GOLDEN.exists(), "golden image missing; see the module docstring"
    golden = cv2.cvtColor(cv2.imread(str(GOLDEN)), cv2.COLOR_BGR2RGB)
    assert golden.shape == frame.shape
    diff = np.abs(golden.astype(np.int16) - frame.astype(np.int16))
    mean = diff.mean()
    changed = (diff.max(axis=2) > CHANGED_LEVEL).mean()
    assert mean <= MAX_MEAN_DIFF, f"render drifted from golden (mean diff {mean:.2f})"
    assert changed <= MAX_CHANGED_SHARE, f"{changed:.2%} of pixels changed strongly"
