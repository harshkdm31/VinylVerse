"""The first beat-reactive scene: the turntable room driven by a timing sheet.

The record turns at 33 1/3 RPM. Every beat sends a ripple from the label to
the rim; downbeats hit harder, louder passages hit harder, and the drop
sends the strongest ripple of all.
"""

from __future__ import annotations

import numpy as np

from ..clock import Clock
from ..render import Canvas, Grid
from .turntable_room import LABEL_R, NIGHT, RECORD_R, Palette, spin_at, turntable_room

RIPPLE_BEATS = 1.25  # beats a ripple takes to cross from label to rim
RIPPLE_FADE = 0.55  # seconds for a ripple to fade to ~37%


def ripples_at(clock: Clock, t: float) -> list[tuple[float, float]]:
    """Rings on the record at time t, as (radius, strength)."""
    travel = RIPPLE_BEATS * clock.period
    speed = (RECORD_R - LABEL_R) / travel
    out = []
    downs = set(np.round(clock.downbeats, 3))
    for b in clock.beats[(clock.beats <= t) & (clock.beats > t - travel)]:
        age = t - b
        level = 0.35 + 0.65 * clock.band_at("low", b + 0.02)
        if round(float(b), 3) in downs:
            level *= 1.3
        if clock.drop is not None and abs(b - clock.drop) < 1e-3:
            level *= 1.8
        out.append((LABEL_R + speed * age, float(min(1.5, level * np.exp(-age / RIPPLE_FADE)))))
    return out


def beat_vinyl(grid: Grid, clock: Clock, t: float, palette: Palette = NIGHT) -> Canvas:
    return turntable_room(grid, spin=spin_at(t), palette=palette, ripples=ripples_at(clock, t))
