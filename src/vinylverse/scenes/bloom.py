"""Bloom: a rose grows from the record's spindle and opens; later its petals
fall, land on the record and turn with it.
"""

from __future__ import annotations

import numpy as np

from .. import shapes as S
from .scripted import set_piece
from .turntable_room import PLINTH, RECORD, SQUASH, spin_at

STEM_HEIGHT = 0.16  # screen units when fully grown
HEAD_R = 0.05  # flower head radius when fully open
FALL_SECONDS = 1.3


def _base() -> tuple[float, float]:
    """Screen position of the spindle, where the stem stands."""
    return PLINTH[0] + RECORD[0], PLINTH[1] + RECORD[1] * SQUASH


def _growth(spec, t: float) -> tuple[float, float]:
    """(stem growth, openness), each 0..1."""
    rose = spec.get("rose")
    if rose is None:
        return 0.0, 0.0
    bud, bloom = rose.params["bud"], max(rose.params["bloom"], rose.params["bud"] + 1e-3)
    grow = float(S.smoothstep(bud, bud + 0.45 * (bloom - bud) + 0.3, t))
    open_ = float(S.smoothstep(bud + 0.4 * (bloom - bud), bloom, t))
    return grow, open_


def _head(spec, t: float) -> tuple[float, float, float]:
    """Screen centre and radius of the flower head."""
    bx, by = _base()
    grow, open_ = _growth(spec, t)
    return bx, by - STEM_HEIGHT * grow, HEAD_R * (0.3 + 0.7 * open_) * grow


@set_piece("rose", "record")
def rose(c, view, effect, clock, t, spec):
    u, v, px, p = view.u, view.v, view.px, view.palette
    grow, open_ = _growth(spec, t)
    if grow <= 0:
        return
    bx, by = _base()
    hx, hy, hr = _head(spec, t)
    sway = 0.004 * np.sin(2 * np.pi * t / (4 * clock.period)) * grow
    stem = S.segment(u, v, bx, by, hx + sway, hy + hr * 0.6, 0.004)
    leaves = []
    for side, frac in ((-1, 0.35), (1, 0.6)):
        lx, ly = bx + side * 0.018 * grow, by - STEM_HEIGHT * grow * frac
        ru, rv = S.rotate(u, v, lx, ly, side * 0.6)
        leaves.append(S.ellipse(ru, rv, lx, ly, 0.02 * grow, 0.008 * grow))
    green = S.union(stem, *leaves)
    c.paint(S.fill(green - 0.003, px), 0.03, (0.04, 0.08, 0.05))
    c.paint(S.fill(green, px), 0.62, p.stem)

    # Head: overlapping petals in two rings, spreading as it opens.
    hx += sway
    petals = []
    for ring, (count, reach, size) in enumerate(((5, 0.55, 0.55), (4, 0.25, 0.45))):
        for k in range(count):
            a = 2 * np.pi * k / count + ring * 0.6 + 0.3
            cx = hx + np.cos(a) * hr * reach * open_
            cy = hy + np.sin(a) * hr * reach * open_ * 0.7
            petals.append((S.circle(u, v, cx, cy, hr * size), ring))
    bud = S.ellipse(u, v, hx, hy, hr * 0.42, hr * 0.55)
    outline = S.union(bud, *[d for d, _ in petals]) - 0.003
    c.paint(S.fill(outline, px), 0.03, (0.10, 0.02, 0.05))
    for d, ring in petals:
        c.paint(S.fill(d, px), 0.62 + 0.12 * ring, p.rose)
    centre = 0.5 + 0.5 * np.sin(np.hypot(u - hx, v - hy) / max(hr, 1e-3) * 14)
    c.paint(S.fill(bud, px), 0.72 + 0.2 * centre, S.mix(p.rose, (1.0, 0.75, 0.75), 0.25))
    if open_ > 0.95:
        c.add_light(0.25 * np.exp(-((u - hx) ** 2 + (v - hy) ** 2) / (hr * 2.5) ** 2), p.rose)


@set_piece("petals", "record")
def petals(c, view, effect, clock, t, spec):
    u, v, px, p = view.u, view.v, view.px, view.palette
    start, count = effect.params["start"], effect.params["count"]
    spin = spec.get("spin")
    rpm = spin.params["rpm"] if spin else 0.0
    hx, hy, hr = _head(spec, t)
    rng = np.random.default_rng(11)
    for i in range(count):
        release = start + i * clock.period
        if t < release:
            break
        radius = 0.12 + 0.15 * rng.random()
        angle = rng.random() * 2 * np.pi
        tumble = rng.random() * 6.0
        land = release + FALL_SECONDS
        fixed = angle - spin_at(land, rpm)  # the spot on the record it lands on
        lx, ly = view.at(radius, fixed)
        if t < land:
            k = (t - release) / FALL_SECONDS
            sx, sy = view.at(radius, angle - view.spin)  # where it will land, ignoring spin while falling
            x = hx + (sx - hx) * k + 0.02 * np.sin(k * 7 + i)
            y = hy + (sy - hy) * k * k
            rot = tumble + 5.0 * k
            lum = 0.80
        else:
            x, y, rot, lum = lx, ly, tumble + fixed + view.spin, 0.70
        ru, rv = S.rotate(u, v, x, y, rot)
        d = S.ellipse(ru, rv, x, y, 0.016, 0.009)
        c.paint(S.fill(d - 0.002, px), 0.03, (0.10, 0.02, 0.05))
        c.paint(S.fill(d, px), lum, p.rose)
