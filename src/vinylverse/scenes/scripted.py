"""Render any SceneSpec: the bridge from a checked script to pixels.

Core blocks (spin, ripples, lamp, flash, liquid) set the turntable room's
own parameters. Set-piece blocks (snow, trees, ball, rose and the rest)
register a drawing function in SET_PIECES; each draws either on the
record (it turns with it) or over the whole room.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..clock import Clock
from ..lang.run import build_spec, drop_time
from ..lang.spec import Effect, SceneSpec
from ..render import Canvas, Grid
from .palettes import palette as palette_named
from .turntable_room import LABEL_R, RECORD_R, RecordView, spin_at, turntable_room

RIPPLE_BEATS = 1.25  # beats a ripple takes to cross from label to rim
RIPPLE_FADE = 0.55  # seconds for a ripple to fade to ~37%
FLASH_FADE = 0.3  # seconds for a flash to fade to ~37%
EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@dataclass(frozen=True)
class SetPiece:
    where: str  # "record" or "room"
    draw: Callable  # (canvas, RecordView | Grid, effect, clock, t, spec) -> None


SET_PIECES: dict[str, SetPiece] = {}
CORE = {"template", "spin", "ripples", "lamp", "flash", "liquid"}


def set_piece(name: str, where: str):
    """Decorator: register the drawing function for a catalog block."""
    def register(fn):
        SET_PIECES[name] = SetPiece(where, fn)
        return fn
    return register


def ripples_at(clock: Clock, t: float, on: str = "beats", strength: float = 1.0,
               liquid: float = 0.0) -> list[tuple[float, float]]:
    """Rings on the record at time t, as (radius, strength)."""
    travel = RIPPLE_BEATS * clock.period * (1.0 + 0.4 * liquid)  # liquid rings travel slower
    speed = (RECORD_R - LABEL_R) / travel
    fade = RIPPLE_FADE * (1.0 + 0.6 * liquid)
    hits = clock.beats if on == "beats" else clock.downbeats
    downs = set(np.round(clock.downbeats, 3))
    drop = drop_time(clock)
    out = []
    for b in hits[(hits <= t) & (hits > t - travel)]:
        age = t - b
        level = 0.35 + 0.65 * clock.band_at("low", b + 0.02)
        if on == "beats" and round(float(b), 3) in downs:
            level *= 1.3
        if abs(b - drop) < 1e-3:
            level *= 1.8
        out.append((LABEL_R + speed * age, float(min(1.5, strength * level * np.exp(-age / fade)))))
    return out


def lamp_at(clock: Clock, t: float, pulse: float = 0.2, breathe: float = 0.25) -> float:
    """Lamp level: breathes with the overall loudness and kicks on each beat."""
    return 1.0 - breathe + breathe * clock.energy_at(t) + pulse * clock.pulse(t, decay=0.15)


def flash_at(flashes: list[Effect], t: float) -> float:
    total = 0.0
    for f in flashes:
        since = t - f.params["at"]
        if since >= 0:
            total += f.params["strength"] * np.exp(-since / FLASH_FADE)
    return float(min(1.0, total))


def render_spec(grid: Grid, spec: SceneSpec, clock: Clock, t: float) -> Canvas:
    spin = spec.get("spin")
    rip = spec.get("ripples")
    lamp = spec.get("lamp")
    liquid = spec.get("liquid")
    wet = liquid.params["strength"] if liquid else 0.0

    on_record, in_room = [], []
    for e in spec.effects:
        piece = SET_PIECES.get(e.name)
        if piece is None:
            continue
        layer = (lambda c, target, e=e, piece=piece: piece.draw(c, target, e, clock, t, spec))
        (on_record if piece.where == "record" else in_room).append(layer)

    return turntable_room(
        grid,
        spin=spin_at(t, spin.params["rpm"]) if spin else 0.0,
        palette=palette_named(spec.palette),
        ripples=ripples_at(clock, t, rip.params["on"], rip.params["strength"], wet) if rip else (),
        lamp=lamp_at(clock, t, lamp.params["pulse"], lamp.params["breathe"]) if lamp else 1.0,
        flash=flash_at(spec.all("flash"), t),
        ripple_width=1.0 + 0.8 * wet,
        ripple_depth=1.0 + 1.5 * wet,
        on_record=on_record,
        in_room=in_room,
    )


def scripted(spec: SceneSpec):
    """A scene function (grid, clock, t) -> Canvas for render_clip."""
    return lambda grid, clock, t: render_spec(grid, spec, clock, t)


def example(name: str) -> str:
    """Source of a bundled example script, e.g. example("classic")."""
    path = EXAMPLES / f"{name}.py"
    if not path.exists():
        names = ", ".join(sorted(p.stem for p in EXAMPLES.glob("*.py")))
        raise ValueError(f"no example '{name}'; available: {names}")
    return path.read_text()


def load_scene(source: str, clock: Clock) -> SceneSpec:
    return build_spec(source, clock)


# Set pieces register themselves when imported.
from . import bloom, liquid, snow  # noqa: E402,F401
