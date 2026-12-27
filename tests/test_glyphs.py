import numpy as np
import pytest

from vinylverse.glyphs import GlyphAtlas


@pytest.fixture(scope="module")
def atlas():
    return GlyphAtlas.build(cell_w=6, cell_h=10)


def test_tiles_match_cell_size(atlas):
    assert atlas.tiles.shape == (len(atlas.chars), 10, 6)
    assert atlas.tiles.dtype == np.uint8


def test_glyphs_sorted_by_ink(atlas):
    assert atlas.chars[0] == " "
    assert np.all(np.diff(atlas.coverage) >= 0)
    assert atlas.coverage[0] == 0.0 and atlas.coverage[-1] == 1.0


def test_dark_cells_stay_blank(atlas):
    idx = atlas.indices(np.zeros((4, 5)))
    assert np.all(idx == 0)


def test_brighter_cells_get_denser_glyphs(atlas):
    lum = np.linspace(0, 1, 50)[None, :].repeat(8, axis=0)
    cov = atlas.coverage[atlas.indices(lum)].mean(axis=0)
    # Average ink rises with brightness, band to band.
    assert np.corrcoef(lum[0], cov)[0, 1] > 0.95


def test_indices_are_deterministic(atlas):
    lum = np.random.default_rng(0).random((20, 30))
    assert np.array_equal(atlas.indices(lum), atlas.indices(lum))


def test_rejects_tiny_cells():
    with pytest.raises(ValueError):
        GlyphAtlas.build(cell_w=1, cell_h=1)
