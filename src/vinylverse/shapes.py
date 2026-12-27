"""Shape helpers: signed distance functions and masks on cell coordinates.

Every shape is a signed distance field (negative inside, positive outside).
``fill`` turns a distance into a soft 0..1 mask, so edges are anti-aliased at
the size of one character cell. Everything works on whole numpy arrays.
"""

from __future__ import annotations

import numpy as np

Array = np.ndarray


def smoothstep(edge0: float, edge1: float, x) -> Array:
    """Hermite step from 0 at ``edge0`` to 1 at ``edge1``."""
    t = np.clip((np.asarray(x, dtype=np.float32) - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def fill(d, px: float, soft: float = 1.0) -> Array:
    """Opacity mask from a signed distance: 1 inside, 0 outside, a soft edge ``soft`` cells wide."""
    w = max(px * soft, 1e-6)
    return np.clip(0.5 - np.asarray(d, dtype=np.float32) / w, 0.0, 1.0)


def circle(u, v, cx: float, cy: float, r: float) -> Array:
    return np.hypot(u - cx, v - cy) - r


def ellipse(u, v, cx: float, cy: float, rx: float, ry: float) -> Array:
    """Approximate distance to an axis-aligned ellipse (good enough for masks)."""
    k = np.hypot((u - cx) / rx, (v - cy) / ry)
    return (k - 1.0) * min(rx, ry)


def round_rect(u, v, cx: float, cy: float, hw: float, hh: float, r: float = 0.0) -> Array:
    """Box centred at (cx, cy) with half-size (hw, hh) and corner radius r."""
    qx = np.abs(u - cx) - (hw - r)
    qy = np.abs(v - cy) - (hh - r)
    outside = np.hypot(np.maximum(qx, 0.0), np.maximum(qy, 0.0))
    inside = np.minimum(np.maximum(qx, qy), 0.0)
    return outside + inside - r


def segment(u, v, ax: float, ay: float, bx: float, by: float, r: float) -> Array:
    """Capsule: the segment from a to b, thickened to radius r."""
    pax, pay = u - ax, v - ay
    bax, bay = bx - ax, by - ay
    h = np.clip((pax * bax + pay * bay) / (bax * bax + bay * bay), 0.0, 1.0)
    return np.hypot(pax - bax * h, pay - bay * h) - r


def rotate(u, v, cx: float, cy: float, angle: float) -> tuple[Array, Array]:
    """Coordinates rotated by ``-angle`` around (cx, cy), to draw a shape rotated by ``angle``."""
    c, s = np.cos(angle), np.sin(angle)
    du, dv = u - cx, v - cy
    return cx + du * c + dv * s, cy - du * s + dv * c


def tilt(u, v, cx: float, cy: float, squash: float) -> tuple[Array, Array]:
    """Map screen coordinates onto a flat surface seen at an angle.

    A circle drawn in the returned coordinates appears as an ellipse squashed
    vertically by ``squash`` (1 = seen from directly above).
    """
    return u - cx, (v - cy) / squash


def union(*ds) -> Array:
    return np.minimum.reduce([np.asarray(d) for d in ds])


def subtract(d, cut) -> Array:
    return np.maximum(d, -cut)


def mix(a, b, t):
    """Linear blend; works for scalars, fields and RGB triples or fields."""
    a = np.asarray(a, dtype=np.float32)
    b = np.asarray(b, dtype=np.float32)
    t = np.asarray(t, dtype=np.float32)
    if t.ndim and (a.ndim == 1 or b.ndim == 1 or a.ndim == t.ndim + 1 or b.ndim == t.ndim + 1):
        t = t[..., None]
    return a + (b - a) * t
