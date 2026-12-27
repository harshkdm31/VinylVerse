import numpy as np
import pytest

from vinylverse.glyphs import GlyphAtlas
from vinylverse.render import Canvas, FrameSpec, Grid, assemble_frame, compose


@pytest.fixture(scope="module")
def spec():
    return FrameSpec().scaled(0.25)


@pytest.fixture(scope="module")
def atlas(spec):
    return GlyphAtlas.build(spec.cell_w, spec.cell_h)


def test_scaled_spec_keeps_whole_cells(spec):
    assert spec.width % spec.cell_w == 0
    assert spec.scene_height % spec.cell_h == 0


def test_grid_is_centred(spec):
    g = Grid(spec)
    assert g.shape == (spec.rows, spec.cols)
    assert abs(g.u.mean()) < 1e-4
    assert g.u.min() > -0.5 and g.u.max() < 0.5


def test_empty_canvas_renders_background(spec, atlas):
    canvas = Canvas(Grid(spec))
    img = compose(atlas, canvas.lum, canvas.color, spec)
    assert img.shape == (spec.rows * spec.cell_h, spec.cols * spec.cell_w, 3)
    assert np.all(img == np.array(spec.background, dtype=np.uint8))


def test_paint_mixes_by_mask(spec):
    canvas = Canvas(Grid(spec))
    canvas.paint(1.0, 0.8, (1.0, 0.0, 0.0))
    canvas.paint(0.5, 0.0, (0.0, 0.0, 1.0))
    assert np.allclose(canvas.lum, 0.4)
    assert np.allclose(canvas.color[0, 0], (0.5, 0.0, 0.5))


def test_bright_cells_draw_coloured_ink(spec, atlas):
    canvas = Canvas(Grid(spec))
    canvas.paint(1.0, 1.0, (0.0, 1.0, 0.0))
    img = compose(atlas, canvas.lum, canvas.color, spec)
    assert img[..., 1].mean() > 60  # green ink
    assert img[..., 0].max() <= spec.background[0]  # no red beyond the background


def test_frame_has_full_size(spec, atlas):
    canvas = Canvas(Grid(spec))
    frame = assemble_frame(compose(atlas, canvas.lum, canvas.color, spec), spec)
    assert frame.shape == (spec.height, spec.width, 3)


def test_atlas_size_must_match(spec):
    other = GlyphAtlas.build(spec.cell_w + 1, spec.cell_h)
    canvas = Canvas(Grid(spec))
    with pytest.raises(ValueError):
        compose(other, canvas.lum, canvas.color, spec)


def test_glow_only_brightens(spec, atlas):
    from vinylverse.render import glow

    canvas = Canvas(Grid(spec))
    canvas.paint(1.0, 0.3, (0.5, 0.5, 0.5))
    canvas.paint(np.pad(np.ones((4, 4)), ((10, spec.rows - 14), (10, spec.cols - 14))), 1.0, (1.0, 0.8, 0.3))
    base = compose(atlas, canvas.lum, canvas.color, spec)
    lit = glow(base, canvas.lum, canvas.color, spec)
    assert np.all(lit >= base)
    assert lit.astype(int).sum() > base.astype(int).sum()


def test_panel_fills_the_area_under_the_scene(spec, atlas):
    from vinylverse.render import panel_size

    canvas = Canvas(Grid(spec))
    pw, ph = panel_size(spec)
    panel = np.full((ph, pw, 3), 200, np.uint8)
    frame = assemble_frame(compose(atlas, canvas.lum, canvas.color, spec), spec, panel)
    assert np.all(frame[spec.scene_height:] == 200)
    with pytest.raises(ValueError, match="panel must be"):
        assemble_frame(compose(atlas, canvas.lum, canvas.color, spec), spec, panel[:-1])


@pytest.mark.parametrize("factor", [0.2, 0.25, 0.3, 0.33, 0.5, 0.7])
def test_scaled_frames_are_even_for_video(factor):
    s = FrameSpec().scaled(factor)
    assert s.width % 2 == 0 and s.height % 2 == 0
    assert s.width % s.cell_w == 0 and s.scene_height % s.cell_h == 0
