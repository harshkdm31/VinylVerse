import numpy as np
import pytest

from vinylverse.lang.catalog import PALETTES as NAMES
from vinylverse.render import FrameSpec, Grid
from vinylverse.scenes import turntable_room
from vinylverse.scenes.palettes import PALETTES, palette


def test_every_language_palette_exists():
    assert set(NAMES) == set(PALETTES)


@pytest.mark.parametrize("name", sorted(PALETTES))
def test_palette_colours_are_valid(name):
    p = palette(name)
    for field, value in vars(p).items():
        colours = value if field == "books" else (value,)
        for rgb in colours:
            assert len(rgb) == 3 and all(0.0 <= x <= 1.0 for x in rgb), (name, field)


def test_palettes_look_different():
    grid = Grid(FrameSpec().scaled(0.25))
    means = [turntable_room(grid, palette=palette(n)).color.mean(axis=(0, 1)) for n in sorted(PALETTES)]
    for i in range(len(means)):
        for j in range(i + 1, len(means)):
            assert np.abs(means[i] - means[j]).sum() > 0.05


def test_unknown_palette():
    with pytest.raises(ValueError, match="choose from"):
        palette("sepia")
