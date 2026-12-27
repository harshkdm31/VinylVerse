import numpy as np

from vinylverse import shapes


def grid(n=101):
    v, u = np.mgrid[-1:1:n * 1j, -1:1:n * 1j].astype(np.float32)
    return u, v


def test_circle_sign():
    u, v = grid()
    d = shapes.circle(u, v, 0, 0, 0.5)
    assert d[50, 50] < 0  # centre inside
    assert d[0, 0] > 0  # corner outside
    assert abs(d[50, 75]) < 0.02  # u = 0.5 lies on the edge


def test_round_rect_contains_centre_not_corner():
    u, v = grid()
    d = shapes.round_rect(u, v, 0, 0, 0.5, 0.3, 0.1)
    assert d[50, 50] < 0
    assert d[50 - 15, 50 + 25] > 0  # the rounded-off corner


def test_segment_distance():
    u, v = grid()
    d = shapes.segment(u, v, -0.5, 0, 0.5, 0, 0.1)
    assert d[50, 50] < 0
    assert d[50, 0] > 0


def test_fill_is_soft_and_bounded():
    m = shapes.fill(np.array([-1.0, 0.0, 1.0]), px=0.5)
    assert m[0] == 1.0 and m[2] == 0.0
    assert 0.0 < m[1] < 1.0


def test_tilt_squashes_vertically():
    u, v = grid()
    pu, pv = shapes.tilt(u, v, 0, 0, 0.5)
    inside = shapes.circle(pu, pv, 0, 0, 0.8) < 0
    rows = np.where(inside.any(axis=1))[0]
    cols = np.where(inside.any(axis=0))[0]
    # The circle shows as an ellipse half as tall as it is wide.
    assert abs((np.ptp(rows) / np.ptp(cols)) - 0.5) < 0.05


def test_mix_rgb_field():
    t = np.array([[0.0, 1.0]], dtype=np.float32)
    out = shapes.mix((0, 0, 0), (1, 1, 1), t)
    assert out.shape == (1, 2, 3)
    assert np.allclose(out[0, 1], 1.0)
