"""The turntable room: a record player on a desk, a bookshelf, a lamp and a plant.

This is the base set piece every vinyl scene builds on. It is painted back to
front on a Canvas in resolution-independent u/v coordinates (see render.Grid).
``spin`` is the record's rotation in radians; later milestones drive it, and
the surface effects, from the song's timing sheet.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from .. import shapes as S
from ..render import Canvas, Grid

RGB = tuple[float, float, float]


@dataclass(frozen=True)
class Palette:
    wall: RGB
    shelf: RGB
    books: tuple[RGB, ...]
    desk: RGB
    plinth: RGB
    plinth_side: RGB
    record: RGB
    record_sheen: RGB
    label_a: RGB
    label_b: RGB
    metal: RGB
    lamp: RGB
    leaf: RGB
    pot: RGB
    led: RGB
    ripple: RGB
    # Set-piece colours, with defaults so a palette only names what it changes.
    snow: RGB = (0.92, 0.95, 1.00)
    pine: RGB = (0.36, 0.66, 0.52)
    rose: RGB = (0.96, 0.26, 0.38)
    stem: RGB = (0.38, 0.70, 0.40)
    glow: RGB = (1.00, 0.80, 0.45)  # warm light from a lamp post or a streak


NIGHT = Palette(
    wall=(0.30, 0.28, 0.62),
    shelf=(0.55, 0.36, 0.30),
    books=(
        (0.78, 0.50, 0.90),
        (0.98, 0.58, 0.36),
        (0.46, 0.78, 0.86),
        (0.94, 0.84, 0.58),
        (0.88, 0.38, 0.50),
        (0.60, 0.52, 0.95),
    ),
    desk=(0.80, 0.50, 0.32),
    plinth=(0.56, 0.48, 0.74),
    plinth_side=(0.36, 0.30, 0.52),
    record=(0.66, 0.58, 0.90),
    record_sheen=(0.90, 0.86, 1.00),
    label_a=(1.00, 0.42, 0.30),
    label_b=(1.00, 0.80, 0.32),
    metal=(0.86, 0.86, 0.96),
    lamp=(1.00, 0.86, 0.48),
    leaf=(0.42, 0.80, 0.50),
    pot=(0.86, 0.46, 0.34),
    led=(1.00, 0.25, 0.25),
    ripple=(1.00, 0.62, 0.38),
)

# Layout, in u/v units (u: -0.5..0.5 across, v: positive down, 0 at the scene's centre).
DESK_TOP = -0.08  # where the wall meets the desk
PLINTH = (-0.01, 0.19)  # turntable centre on screen
SQUASH = 0.60  # how flat the desk surface looks (1 = seen from above)
THICK = 0.034  # plinth thickness on screen
PLINTH_HALF = (0.44, 0.355)  # plinth half-size on the desk plane
RECORD = (-0.07, 0.0)  # record centre, relative to the plinth, on the desk plane
RECORD_R = 0.315
LABEL_R = 0.09
RIPPLE_WIDTH = 0.018
GROOVE_PERIOD = 0.038
PIVOT = (0.345, -0.215)  # tonearm pivot, relative to the plinth, on the desk plane
STYLUS_R, STYLUS_ANGLE = 0.255, 0.30
LAMP = (0.385, -0.215, 0.056)  # globe centre and radius
PLANT = (-0.405, -0.062)  # pot centre
RPM = 100.0 / 3.0  # a 12-inch LP


def spin_at(t: float, rpm: float = RPM) -> float:
    """Record rotation in radians after t seconds at the given speed."""
    return 2.0 * np.pi * rpm / 60.0 * t


# Dust and wear marks fixed to the record, as (radius, angle, size). They turn
# with it, which is what makes the rotation visible: the grooves are circles.
_MARKS = [(0.13, 0.4, 1.0), (0.17, 2.1, 0.7), (0.21, 3.9, 1.2), (0.24, 5.2, 0.8), (0.27, 1.3, 1.0),
          (0.15, 4.6, 0.6), (0.19, 0.9, 0.9), (0.23, 2.8, 0.7), (0.29, 4.1, 1.1), (0.26, 5.9, 0.6)]


@dataclass
class RecordView:
    """What a set piece needs to draw on the turning record.

    ``pu``/``pv`` are desk-plane coordinates, ``r``/``ang`` polar coordinates
    around the record centre, ``disc`` the record's mask, ``spin`` its
    rotation. ``at(radius, angle)`` gives the screen point of a spot fixed to
    the record (it turns with it), and ``SQUASH`` relates plane to screen.
    """

    u: np.ndarray
    v: np.ndarray
    px: float
    pu: np.ndarray
    pv: np.ndarray
    r: np.ndarray
    ang: np.ndarray
    disc: np.ndarray
    spin: float
    palette: "Palette"

    def at(self, radius: float, angle: float) -> tuple[float, float]:
        rx, ry = RECORD
        a = angle + self.spin
        cx, cy = PLINTH
        return cx + rx + radius * np.cos(a), cy + (ry + radius * np.sin(a)) * SQUASH


RecordLayer = Callable[[Canvas, RecordView], None]
RoomLayer = Callable[[Canvas, Grid], None]


def turntable_room(grid: Grid, spin: float = 0.0, palette: Palette = NIGHT,
                   ripples: Sequence[tuple[float, float]] = (), lamp: float = 1.0,
                   flash: float = 0.0, ripple_width: float = 1.0, ripple_depth: float = 1.0,
                   on_record: Sequence[RecordLayer] = (), in_room: Sequence[RoomLayer] = ()) -> Canvas:
    """Paint the room with the record turned by ``spin`` radians.

    ``ripples`` are rings travelling outward across the vinyl, each given as
    (radius on the record, strength 0..1). Beat-reactive scenes add one per beat.
    ``lamp`` scales the lamp's brightness and light pool (1 = normal).
    ``flash`` (0..1) lifts the whole room for a moment, as on a drop.
    ``ripple_width`` and ``ripple_depth`` scale the rings (2 = twice as wide or deep).
    ``on_record`` layers draw on the record, under the tonearm; ``in_room`` layers
    draw over the whole room (weather, particles) before the flash and vignette.
    """
    u, v, px = grid.u, grid.v, grid.px
    c = Canvas(grid)
    lum, color = _backdrop(grid, palette)
    c.lum[:], c.color[:] = lum, color
    _lamp(c, u, v, px, palette, lamp)
    _turntable(c, u, v, px, spin, palette, ripples, ripple_width, ripple_depth, on_record)
    _lamplight(c, u, v, palette, lamp)
    for layer in in_room:
        layer(c, grid)
    if flash > 0:
        c.lum = np.clip(c.lum + flash * (0.35 * c.lum + 0.08), 0.0, 1.0)
    _vignette(c, u, v)
    return c


# The wall, shelf, desk and plant never change during a clip, and the
# bookshelf alone costs more than everything else in a frame. They are
# painted once per frame layout and palette, then copied.
_BACKDROPS: dict[tuple, tuple[np.ndarray, np.ndarray]] = {}


def _backdrop(grid: Grid, p: Palette) -> tuple[np.ndarray, np.ndarray]:
    key = (grid.spec, p)
    if key not in _BACKDROPS:
        c = Canvas(grid)
        u, v, px = grid.u, grid.v, grid.px
        _wall(c, u, v, px, p)
        _bookshelf(c, u, v, px, p)
        _desk(c, u, v, px, p)
        _plant(c, u, v, px, p)
        if len(_BACKDROPS) >= 8:
            _BACKDROPS.clear()
        _BACKDROPS[key] = (c.lum.copy(), c.color.copy())
    return _BACKDROPS[key]


def _wall(c, u, v, px, p):
    shade = 0.12 + 0.08 * S.smoothstep(-0.6, DESK_TOP, v)
    c.paint(1.0, shade, p.wall)


def _bookshelf(c, u, v, px, p):
    rng = np.random.default_rng(31)
    for base in (-0.36, -0.145):  # top of each shelf plank
        plank = S.round_rect(u, v, 0.0, base + 0.009, 0.52, 0.009)
        x = -0.50
        while x < 0.50:
            w = float(rng.uniform(0.012, 0.03))
            h = float(rng.uniform(0.10, 0.17))
            if rng.random() < 0.08:  # an occasional gap
                x += w
                continue
            lean = float(rng.normal(0.0, 0.05)) if rng.random() < 0.15 else 0.0
            ru, rv = S.rotate(u, v, x + w / 2, base, lean)
            d = S.round_rect(ru, rv, x + w / 2, base - h / 2, w / 2 - 0.0015, h / 2, 0.002)
            color = p.books[int(rng.integers(len(p.books)))]
            # Spine: a lighter title band near the top, darker near the edges.
            band = np.exp(-(((rv - (base - h * 0.78)) / 0.008) ** 2))
            edge = S.smoothstep(w / 2 - 0.006, w / 2, np.abs(ru - (x + w / 2)))
            lum = 0.62 + 0.25 * band - 0.22 * edge
            c.paint(S.fill(d, px), lum, color)
            x += w
        c.paint(S.fill(plank, px), 0.62, p.shelf)
        # Shadow cast by the plank on the wall below it.
        under = np.clip((v - (base + 0.018)) / 0.03, 0.0, 1.0)
        shadow = (1.0 - under) * (v > base + 0.018) * (np.abs(u) < 0.52)
        c.paint(shadow * 0.6, 0.05, p.wall)


def _desk(c, u, v, px, p):
    top = S.fill(DESK_TOP - v, px)
    depth = S.smoothstep(DESK_TOP, 0.6, v)
    grain = np.sin((v + 0.012 * np.sin(u * 11.0 + v * 5.0)) * 150.0)
    lum = 0.20 + 0.10 * depth + 0.05 * grain
    c.paint(top, lum, p.desk)
    # The back edge where the desk meets the wall.
    c.paint(np.exp(-(((v - DESK_TOP) / 0.006) ** 2)) * 0.8, 0.08, p.desk)


def _plant(c, u, v, px, p):
    pu, pv = PLANT
    # Leaves fan out above the pot, drawn before it so the pot sits in front.
    for k, ang in enumerate(np.linspace(-2.25, -0.85, 9)):
        length = 0.13 + 0.06 * np.sin(k * 1.7) ** 2
        cx = pu + np.cos(ang) * length * 0.5
        cy = pv - 0.035 + np.sin(ang) * length * 0.5
        ru, rv = S.rotate(u, v, cx, cy, ang)
        d = S.ellipse(ru, rv, cx, cy, length / 2, 0.016)
        c.paint(S.fill(d - 0.005, px), 0.03, (0.05, 0.08, 0.06))  # dark edge against the books
        vein = np.exp(-(((rv - cy) / 0.003) ** 2))
        lum = 0.70 + 0.15 * np.sin(k * 2.3) - 0.25 * vein
        c.paint(S.fill(d, px), lum, p.leaf)
    pot = S.round_rect(u, v, pu, pv, 0.036, 0.036, 0.008)
    rim = S.round_rect(u, v, pu, pv - 0.036, 0.042, 0.008, 0.004)
    c.paint(S.fill(pot, px), 0.66 - 4.0 * np.clip(u - pu, 0, 0.05), p.pot)
    c.paint(S.fill(rim, px), 0.78, p.pot)


def _lamp(c, u, v, px, p, level=1.0):
    lx, ly, lr = LAMP
    base = S.ellipse(u, v, lx, -0.02, 0.042, 0.012)
    stand = S.segment(u, v, lx, -0.025, lx, ly + lr * 0.8, 0.004)
    globe = S.circle(u, v, lx, ly, lr)
    c.paint(S.fill(base, px), 0.62, p.metal)
    c.paint(S.fill(stand, px), 0.70, p.metal)
    core = 1.0 - S.smoothstep(0.0, lr, np.hypot(u - lx, v - ly)) * 0.25
    c.paint(S.fill(globe, px), np.clip(core * (0.55 + 0.45 * level), 0, 1), p.lamp)


def _turntable(c, u, v, px, spin, p, ripples=(), width=1.0, depth=1.0, on_record=()):
    cx, cy = PLINTH
    hw, hh = PLINTH_HALF
    pu, pv = S.tilt(u, v, cx, cy, SQUASH)
    su, sv = S.tilt(u, v - THICK, cx, cy, SQUASH)  # the same plane, one thickness lower

    def screen(a, b):
        return cx + a, cy + b * SQUASH

    # Soft shadow on the desk.
    shu, shv = S.tilt(u - 0.02, v - THICK - 0.02, cx, cy, SQUASH)
    shadow = S.fill(S.round_rect(shu, shv, 0, 0, hw, hh, 0.05), px, soft=14)
    c.paint(shadow * 0.75, 0.04, (0.2, 0.1, 0.1))

    # Plinth: side faces, then the top.
    top = S.round_rect(pu, pv, 0, 0, hw, hh, 0.045)
    side = S.round_rect(su, sv, 0, 0, hw, hh, 0.045)
    c.paint(S.fill(S.union(top, side), px), 0.34, p.plinth_side)
    dots = (np.sin(pu * 260) * np.sin(pv * 260) > 0.6) * 0.10  # fine speaker-grille texture
    c.paint(S.fill(top, px), 0.55 + dots, p.plinth)
    rim = np.exp(-((top / 0.004) ** 2))
    c.paint(rim * 0.8, 0.75, p.plinth)

    # Controls: two knobs and a power light.
    for kx in (-0.37, -0.29):
        knob_side = S.circle(su, sv + 0.01, kx, 0.29, 0.026)
        knob = S.circle(pu, pv, kx, 0.29, 0.026)
        c.paint(S.fill(knob_side * SQUASH, px), 0.45, p.metal)
        c.paint(S.fill(knob * SQUASH, px), 0.85, p.metal)
    led = S.circle(pu, pv, 0.37, 0.29, 0.012)
    c.paint(S.fill(led * SQUASH, px), 1.0, p.led)

    # Platter edge, then the record.
    rx, ry = RECORD
    r = np.hypot(pu - rx, pv - ry)
    ang = np.arctan2(pv - ry, pu - rx)
    platter_side = S.circle(su, sv - 0.012 / SQUASH, rx, ry, RECORD_R + 0.014)
    c.paint(S.fill(platter_side * SQUASH, px), 0.55, p.metal)
    c.paint(S.fill((r - RECORD_R - 0.014) * SQUASH, px), 0.62, p.metal)

    disc = S.fill((r - RECORD_R) * SQUASH, px)
    # Ripples push the grooves outward like a wave through liquid, and light them up.
    wave = np.zeros_like(r)
    for radius, strength in ripples:
        wave += strength * np.exp(-(((r - radius) / (RIPPLE_WIDTH * width)) ** 2))
    wave = np.clip(wave, 0.0, 1.5)
    on_vinyl = S.smoothstep(LABEL_R, LABEL_R + 0.02, r)
    wave *= on_vinyl
    grooves = (0.5 + 0.5 * np.cos(2 * np.pi * (r - 0.012 * depth * wave) / GROOVE_PERIOD)) ** 2
    # Pressing variations: groove brightness drifts slowly around the disc and turns with it.
    grooves *= 0.82 + 0.18 * np.cos(2.0 * (ang - spin) + 3.0 * np.sin(r * 9.0))
    light = -2.25  # direction of the light streak across the vinyl
    sheen = _streak(ang, light, 0.28) + _streak(ang, light + np.pi, 0.28)
    sheen *= S.smoothstep(LABEL_R, LABEL_R + 0.05, r)
    lum = 0.04 + 0.36 * grooves + 0.95 * sheen * (0.35 + 0.65 * grooves)
    lum = lum + 0.55 * wave * (0.4 + 0.6 * grooves)
    color = S.mix(p.record, p.record_sheen, np.clip(sheen, 0, 1))
    color = S.mix(color, p.ripple, np.clip(wave, 0, 1))
    c.paint(disc, np.clip(lum, 0, 1), color)
    marks = np.zeros_like(r)
    for mr, ma, size in _MARKS:
        a = ma + spin
        du = pu - (rx + mr * np.cos(a))
        dv = pv - (ry + mr * np.sin(a))
        marks += np.exp(-(du * du + dv * dv) / (0.0055 * size) ** 2)
    c.paint(disc * np.clip(marks, 0, 1) * 0.8, 0.75, p.record_sheen)
    edge = np.exp(-(((r - RECORD_R + 0.004) / 0.004) ** 2))
    c.paint(edge * 0.9, 0.80, p.record_sheen)

    # Label: a two-colour swirl that turns with the record.
    label = S.fill((r - LABEL_R) * SQUASH, px)
    swirl = 0.5 + 0.5 * np.sin(2.0 * (ang - spin) + r * 55.0)
    c.paint(label, 0.80 + 0.20 * swirl, S.mix(p.label_a, p.label_b, swirl))
    ring = np.exp(-(((r - LABEL_R) / 0.004) ** 2))
    c.paint(ring * 0.8, 0.25, p.label_a)
    c.paint(S.fill((r - 0.009) * SQUASH, px), 0.85, p.metal)  # spindle

    if on_record:
        view = RecordView(u, v, px, pu, pv, r, ang, disc, spin, p)
        for layer in on_record:
            layer(c, view)

    # Tonearm: pivot base, shadow, then the raised arm.
    pvx, pvy = PIVOT
    tx = rx + STYLUS_R * np.cos(STYLUS_ANGLE)
    ty = ry + STYLUS_R * np.sin(STYLUS_ANGLE)
    pivot_s = screen(pvx, pvy)
    stylus_s = screen(tx, ty)
    dx, dy = stylus_s[0] - pivot_s[0], stylus_s[1] - pivot_s[1]
    n = np.hypot(dx, dy)
    dx, dy = dx / n, dy / n
    lift = 0.032

    base_side = S.circle(su, sv, pvx, pvy, 0.055)
    base = S.circle(pu, pv, pvx, pvy, 0.055)
    c.paint(S.fill(base_side * SQUASH, px), 0.50, p.metal)
    c.paint(S.fill(base * SQUASH, px), 0.78, p.metal)

    arm_shadow = S.union(
        S.segment(u, v, pivot_s[0] + 0.012, pivot_s[1] + 0.006, stylus_s[0] + 0.012, stylus_s[1] + 0.004, 0.004),
        S.segment(u, v, pivot_s[0] - dx * 0.06 + 0.012, pivot_s[1] - dy * 0.06 + 0.006,
                  pivot_s[0] + 0.012, pivot_s[1] + 0.006, 0.012),
    )
    c.paint(S.fill(arm_shadow, px, soft=4) * 0.65, 0.06, (0.1, 0.08, 0.2))

    ax, ay = pivot_s[0], pivot_s[1] - lift
    bx, by = stylus_s[0], stylus_s[1] - lift * 0.35
    post = S.segment(u, v, pivot_s[0], pivot_s[1], ax, ay, 0.009)
    weight = S.segment(u, v, ax - dx * 0.065, ay - dy * 0.065, ax - dx * 0.02, ay - dy * 0.02, 0.013)
    arm = S.segment(u, v, ax, ay, bx, by, 0.0055)
    head = S.segment(u, v, bx - dx * 0.006, by - dy * 0.006, bx + dx * 0.026, by + dy * 0.026, 0.011)
    # A dark outline first, so the thin metal parts stand out over the grooves.
    outline = S.union(post, weight, arm, head) - 0.006
    c.paint(S.fill(outline, px), 0.02, (0.05, 0.04, 0.10))
    for d, lum in ((post, 0.7), (weight, 0.8), (arm, 1.0), (head, 0.92)):
        c.paint(S.fill(d, px), lum, p.metal)


def _streak(ang, centre, width):
    """Narrow highlight band around one angle (with wrap-around)."""
    d = np.angle(np.exp(1j * (ang - centre)))
    return np.exp(-((d / width) ** 2)).astype(np.float32)


def _lamplight(c, u, v, p, level=1.0):
    lx, ly, _ = LAMP
    d2 = (u - lx) ** 2 + ((v - ly) * 1.3) ** 2
    c.add_light(0.30 * level * np.exp(-d2 / 0.05), p.lamp)


def _vignette(c, u, v):
    d = np.hypot(u * 1.1, v * 0.85)
    c.lum *= 1.0 - 0.45 * S.smoothstep(0.45, 0.8, d)
