"""Snow diorama: snow settles on the record, trees and a lamp post stand on
it, a small figure appears, and it can all melt away again.
"""

from __future__ import annotations

import cv2
import numpy as np

from .. import shapes as S
from .palettes import palette
from .scripted import set_piece
from .turntable_room import LABEL_R, RECORD_R, SQUASH

TREE_SPOTS = [(0.235, 0.35), (0.20, 1.55), (0.255, 2.45), (0.185, 3.35), (0.245, 4.30), (0.215, 5.15),
              (0.27, 5.85), (0.165, 0.95), (0.275, 3.85)]
LAMP_SPOT = (0.205, 2.05)
FIGURE_SPOT = (0.15, 4.75)


def _melt(spec, t: float) -> float:
    """0 before any melt, 1 once the snow is gone."""
    m = spec.get("melt")
    if m is None:
        return 0.0
    return float(S.smoothstep(m.params["start"], max(m.params["end"], m.params["start"] + 1e-3), t))


def _cover(spec, t: float) -> float:
    """How much of the record is under snow, 0..1."""
    c = spec.get("snow_cover")
    if c is None:
        return 0.0
    a = float(S.smoothstep(c.params["start"], max(c.params["full"], c.params["start"] + 1e-3), t))
    return a * (1.0 - _melt(spec, t))


@set_piece("snow_cover", "record")
def snow_cover(c, view, effect, clock, t, spec):
    amount = _cover(spec, t)
    if amount <= 0:
        return
    # Drifts fixed to the record, so the snow turns with it.
    a = view.ang - view.spin
    du, dv = view.r * np.cos(a), view.r * np.sin(a)
    drift = 0.5 + 0.18 * (np.sin(du * 23 + 1.3) + np.sin(dv * 19 + du * 7) + np.sin((du + dv) * 31))
    mask = view.disc * S.smoothstep(drift - 0.08, drift + 0.08, amount * 1.25)
    sparkle = (np.sin(du * 310) * np.sin(dv * 290) > 0.92) * 0.15
    c.paint(mask, 0.86 + sparkle - 0.12 * (view.r / RECORD_R), view.palette.snow)
    # Keep the record's edge readable once it is white.
    rim = np.exp(-(((view.r - RECORD_R + 0.003) / 0.005) ** 2)) * amount
    c.paint(rim * 0.8, 0.18, (0.25, 0.30, 0.50))


@set_piece("melt", "record")
def melt(c, view, effect, clock, t, spec):
    """Melting is handled by snow_cover and snowfall; this adds wet shine as it goes."""
    m = _melt(spec, t)
    if 0 < m < 1:
        shine = np.exp(-(((view.r - (LABEL_R + (RECORD_R - LABEL_R) * m)) / 0.02) ** 2)) * view.disc
        c.paint(shine * 0.5 * np.sin(np.pi * m), 0.9, view.palette.record_sheen)


def _upright(view, spots):
    """Screen base points for objects standing on the record, back to front."""
    pts = [(view.at(r, a), i) for i, (r, a) in enumerate(spots)]
    return sorted(pts, key=lambda p: p[0][1])


@set_piece("trees", "record")
def trees(c, view, effect, clock, t, spec):
    u, v, px, p = view.u, view.v, view.px, view.palette
    snowy = _cover(spec, t)
    for (bx, by), i in _upright(view, TREE_SPOTS[: effect.params["count"]]):
        h = 0.095 + 0.015 * ((i * 37) % 3)
        trunk = S.round_rect(u, v, bx, by - 0.006, 0.0035, 0.007)
        c.paint(S.fill(trunk, px), 0.35, (0.45, 0.30, 0.22))
        # Three tiers, bottom to top, as (base, apex) heights in tree heights and half-width.
        for k, (lo, hi, w) in enumerate(((0.0, 0.55, 0.040), (0.28, 0.80, 0.032), (0.55, 1.0, 0.022))):
            base, apex = by - 0.012 - lo * h, by - 0.012 - hi * h
            frac = np.clip((v - apex) / (base - apex), 0.0, 1.0)  # 0 at the apex, 1 at the base
            inside = (v >= apex) & (v <= base)
            mask = S.fill(np.abs(u - bx) - w * frac, px) * inside
            c.paint(S.fill(np.abs(u - bx) - w * frac - 0.004, px) * inside, 0.05, (0.05, 0.10, 0.10))
            shade = 0.58 + 0.10 * k - 0.12 * np.clip((u - bx) / w, 0, 1)
            colour = S.mix(p.pine, p.snow, np.clip(snowy * (1.0 - frac) * 1.4, 0, 0.85))
            c.paint(mask, shade + 0.25 * snowy * (1.0 - frac), colour)


@set_piece("lamp_post", "record")
def lamp_post(c, view, effect, clock, t, spec):
    u, v, px, p = view.u, view.v, view.px, view.palette
    (bx, by) = view.at(*LAMP_SPOT)
    on = float(S.smoothstep(effect.params["on"], effect.params["on"] + 0.25, t))
    on *= 0.9 + 0.1 * clock.pulse(t, decay=0.2) if on > 0 else 1.0
    pole = S.segment(u, v, bx, by, bx, by - 0.13, 0.0035)
    arm = S.segment(u, v, bx, by - 0.13, bx + 0.02, by - 0.134, 0.003)
    head = S.round_rect(u, v, bx + 0.022, by - 0.127, 0.010, 0.007, 0.002)
    c.paint(S.fill(S.union(pole, arm) - 0.0025, px), 0.03, (0.05, 0.05, 0.10))
    c.paint(S.fill(S.union(pole, arm), px), 0.55, p.metal)
    c.paint(S.fill(head, px), 0.45 + 0.55 * on, S.mix(p.metal, p.glow, on))
    if on > 0:
        pool = np.exp(-(((u - bx - 0.01) / 0.045) ** 2 + ((v - by) / (0.045 * SQUASH)) ** 2)) * view.disc
        c.add_light(0.25 * on * pool, p.glow)
        cone = np.exp(-(((u - bx - 0.022) / (0.008 + 0.35 * np.clip(v - by + 0.127, 0, 1))) ** 2))
        cone *= (v > by - 0.127) & (v < by)
        c.add_light(0.18 * on * cone, p.glow)


@set_piece("figure", "record")
def figure(c, view, effect, clock, t, spec):
    u, v, px, p = view.u, view.v, view.px, view.palette
    show = float(S.smoothstep(effect.params["appear"], effect.params["appear"] + 0.35, t))
    if show <= 0:
        return
    bx, by = view.at(*FIGURE_SPOT)
    coat = p.label_a
    if effect.params["pose"] == "lying":
        body = S.segment(u, v, bx - 0.03, by - 0.005, bx + 0.016, by - 0.003, 0.009)
        head = S.circle(u, v, bx + 0.032, by - 0.005, 0.009)
    else:
        body = S.segment(u, v, bx, by - 0.010, bx, by - 0.044, 0.009)
        head = S.circle(u, v, bx, by - 0.060, 0.009)
    shadow = S.ellipse(u, v, bx + 0.006, by, 0.022, 0.005)
    c.paint(S.fill(shadow, px, soft=3) * 0.5 * show, 0.05, (0.1, 0.1, 0.2))
    c.paint(S.fill(S.union(body, head) - 0.003, px) * show, 0.03, (0.05, 0.04, 0.08))
    c.paint(S.fill(body, px) * show, 0.75, coat)
    c.paint(S.fill(head, px) * show, 0.80, (0.98, 0.82, 0.70))


@set_piece("snowfall", "room")
def snowfall(c, grid, effect, clock, t, spec):
    start, end = effect.params["start"], effect.params["end"]
    if not (start <= t <= end):
        return
    fade = min(1.0, (t - start) / 0.6, (end - t) / 0.6 + 1e-6)
    density = effect.params["density"] * (1.0 - _melt(spec, t)) * max(0.0, fade)
    n = int(260 * density)
    if n <= 0:
        return
    rows, cols = grid.shape
    rng = np.random.default_rng(7)  # same flakes every frame; time moves them
    x0, y0 = rng.random(400), rng.random(400)
    speed, sway, phase = 0.05 + 0.07 * rng.random(400), rng.random(400), rng.random(400) * 6.28
    size = rng.random(400)
    k = slice(0, n)
    y = (y0[k] + speed[k] * t) % 1.0
    x = (x0[k] + 0.012 * sway[k] * np.sin(1.3 * t + phase[k])) % 1.0
    flakes = np.zeros((rows, cols), np.float32)
    ri = np.clip((y * rows).astype(int), 0, rows - 1)
    ci = np.clip((x * cols).astype(int), 0, cols - 1)
    np.add.at(flakes, (ri, ci), 0.6 + 0.4 * size[k])
    flakes = cv2.GaussianBlur(flakes, (0, 0), 0.8) * 3.0
    flakes = np.clip(flakes, 0, 1)
    c.paint(flakes, 0.95, palette(spec.palette).snow)
