"""Liquid groove: a metal ball drops onto the record, splashes rings through
the vinyl, and a glowing streak runs down the groove.

``liquid(strength=...)`` itself is a core block (it widens and deepens the
beat ripples in scripted.render_spec); this module draws the objects.
"""

from __future__ import annotations

import numpy as np

from .. import shapes as S
from .scripted import set_piece
from .turntable_room import LABEL_R, PLINTH, RECORD, RECORD_R, SQUASH

IMPACT = (0.20, 1.15)  # where the ball lands: (radius, angle) on the record, fixed on screen
BALL_R = 0.042  # screen units
FALL_SECONDS = 0.7
SPLASH_SPEED = 0.22  # plane units per second
STREAK_COLOURS = {"gold": (1.00, 0.80, 0.32), "red": (1.00, 0.32, 0.26), "cyan": (0.30, 0.95, 1.00),
                  "violet": (0.72, 0.45, 1.00)}
STREAK_TURNS = 3.0
STREAK_BEATS = 16.0  # beats for the streak head to run from rim to label


def _impact_plane() -> tuple[float, float]:
    rx, ry = RECORD
    r, a = IMPACT
    return rx + r * np.cos(a), ry + r * np.sin(a)


def _impact_screen() -> tuple[float, float]:
    pu, pv = _impact_plane()
    return PLINTH[0] + pu, PLINTH[1] + pv * SQUASH


@set_piece("ball", "record")
def ball(c, view, effect, clock, t, spec):
    u, v, px, p = view.u, view.v, view.px, view.palette
    land = effect.params["land"]
    sx, sy = _impact_screen()
    if t < land - FALL_SECONDS:
        return
    if t < land:
        k = (land - t) / FALL_SECONDS
        height = 0.9 * k * k  # falls in from above the frame, accelerating
    else:
        since = t - land
        height = 0.05 * np.exp(-since * 3.0) * abs(np.sin(since * 9.0))  # settling bounces
        # Splash: rings spread from the impact point through the vinyl.
        ipu, ipv = _impact_plane()
        d = np.hypot(view.pu - ipu, view.pv - ipv)
        for delay in (0.0, 0.12, 0.24):
            age = since - delay
            if age <= 0:
                continue
            ring = np.exp(-(((d - SPLASH_SPEED * age) / 0.012) ** 2)) * np.exp(-age / 0.7)
            c.add_light(0.55 * ring * view.disc, p.ripple)

    # Shadow on the record: sharper and darker the closer the ball is.
    near = 1.0 / (1.0 + 8.0 * height)
    shadow = S.ellipse(u, v, sx + 0.006, sy + 0.004, BALL_R * (1.4 - 0.4 * near), BALL_R * 0.45)
    c.paint(S.fill(shadow, px, soft=3 + 8 * (1 - near)) * 0.75 * near, 0.03, (0.05, 0.04, 0.10))

    cy = sy - BALL_R - height
    d = np.hypot(u - sx, v - cy)
    body = S.fill(d - BALL_R, px)
    # Chrome: lit from the upper left, a bright glint and a reflected rim.
    nx, ny = (u - sx) / BALL_R, (v - cy) / BALL_R
    nz = np.sqrt(np.clip(1 - nx * nx - ny * ny, 0, 1))
    light = np.clip(-0.55 * nx - 0.6 * ny + 0.58 * nz, 0, 1)
    glint = np.exp(-(((nx + 0.35) ** 2 + (ny + 0.4) ** 2) / 0.03))
    rim = np.clip(1 - nz, 0, 1) ** 3
    lum = 0.25 + 0.6 * light + 0.5 * glint + 0.3 * rim
    colour = S.mix(p.metal, p.ripple, np.clip(rim * 0.6, 0, 1))
    c.paint(S.fill(d - BALL_R - 0.005, px), 0.02, (0.04, 0.04, 0.08))
    c.paint(body, np.clip(lum, 0, 1), colour)


@set_piece("streak", "record")
def streak(c, view, effect, clock, t, spec):
    start = effect.params["start"]
    if t < start:
        return
    head = (t - start) / (STREAK_BEATS * clock.period)  # 0 at the rim, 1 at the label
    span = RECORD_R - LABEL_R
    s = (RECORD_R - view.r) / span  # 0 at the rim, 1 at the label
    # The spiral winds STREAK_TURNS times. At each angle it passes several radii;
    # find the turn nearest this cell and measure the radial distance to it.
    phase = ((view.ang - view.spin - 0.6) / (2 * np.pi)) % 1.0
    turn = np.round(s * STREAK_TURNS - phase)
    s_arm = (turn + phase) / STREAK_TURNS
    line = np.exp(-(((s - s_arm) * span / 0.007) ** 2))
    on_arm = (s_arm >= 0) & (s_arm <= 1)
    behind = head - s_arm
    trail = np.where((behind >= 0) & on_arm, 0.35 + 0.65 * np.exp(-behind / 0.3), 0.0)
    tip = np.exp(-((behind / 0.02) ** 2)) * on_arm
    amount = np.clip(line * (trail + 1.5 * tip), 0, 1) * view.disc
    head_colour = STREAK_COLOURS[effect.params["color"]]
    colour = S.mix(view.palette.label_a, head_colour, np.clip(np.exp(-behind / 0.15), 0, 1))
    c.paint(amount, np.clip(0.8 + 0.2 * tip, 0, 1), colour)
    c.add_light(0.5 * tip * line * view.disc, head_colour)
