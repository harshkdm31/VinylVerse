"""Named colour schemes for the turntable room."""

from __future__ import annotations

from dataclasses import replace

from .turntable_room import NIGHT, Palette

WINTER = replace(
    NIGHT,
    wall=(0.26, 0.36, 0.62),
    books=((0.62, 0.78, 0.95), (0.90, 0.92, 0.98), (0.48, 0.62, 0.90), (0.95, 0.70, 0.45),
           (0.70, 0.55, 0.90), (0.55, 0.85, 0.85)),
    desk=(0.62, 0.48, 0.42),
    plinth=(0.62, 0.70, 0.86),
    plinth_side=(0.36, 0.44, 0.62),
    record=(0.62, 0.70, 0.95),
    record_sheen=(0.90, 0.95, 1.00),
    label_a=(0.95, 0.35, 0.32),
    label_b=(0.98, 0.92, 0.82),
    ripple=(0.75, 0.90, 1.00),
)

DUSK = replace(
    NIGHT,
    wall=(0.48, 0.30, 0.58),
    books=((0.98, 0.62, 0.50), (0.95, 0.80, 0.55), (0.80, 0.45, 0.75), (0.55, 0.50, 0.92),
           (0.98, 0.50, 0.60), (0.70, 0.80, 0.90)),
    desk=(0.78, 0.44, 0.36),
    plinth=(0.70, 0.52, 0.76),
    plinth_side=(0.44, 0.30, 0.52),
    record=(0.78, 0.58, 0.90),
    record_sheen=(1.00, 0.86, 0.92),
    label_a=(1.00, 0.38, 0.42),
    label_b=(1.00, 0.72, 0.38),
    ripple=(1.00, 0.55, 0.40),
)

NEON = replace(
    NIGHT,
    wall=(0.16, 0.12, 0.34),
    books=((0.20, 0.95, 0.95), (1.00, 0.25, 0.80), (0.55, 0.40, 1.00), (0.25, 1.00, 0.55),
           (1.00, 0.85, 0.20), (0.35, 0.60, 1.00)),
    desk=(0.40, 0.30, 0.55),
    plinth=(0.30, 0.30, 0.50),
    plinth_side=(0.18, 0.16, 0.34),
    record=(0.45, 0.50, 0.95),
    record_sheen=(0.60, 1.00, 1.00),
    label_a=(1.00, 0.20, 0.75),
    label_b=(0.20, 0.95, 1.00),
    metal=(0.80, 0.90, 1.00),
    lamp=(1.00, 0.35, 0.85),
    ripple=(0.25, 1.00, 0.95),
    glow=(0.35, 1.00, 0.95),
)

PALETTES: dict[str, Palette] = {"night": NIGHT, "winter": WINTER, "dusk": DUSK, "neon": NEON}


def palette(name: str) -> Palette:
    try:
        return PALETTES[name]
    except KeyError:
        raise ValueError(f"unknown palette '{name}'; choose from {', '.join(PALETTES)}") from None
