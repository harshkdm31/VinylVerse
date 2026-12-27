"""Every building block a scene script may call, with its parameters.

The catalog is the single source of truth: the interpreter validates calls
against it, and the language reference in the docs is generated from it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

TEMPLATES = ("turntable_room", "snow_diorama", "liquid_groove", "bloom")
PALETTES = ("night", "winter", "dusk", "neon")
TEMPLATE_PALETTE = {"turntable_room": "night", "snow_diorama": "winter", "liquid_groove": "dusk", "bloom": "dusk"}


@dataclass(frozen=True)
class Param:
    name: str
    kind: str  # "time" | "number" | "choice" | "int"
    default: object = None  # None = required
    lo: float | None = None
    hi: float | None = None
    choices: tuple[str, ...] = ()
    doc: str = ""

    @property
    def required(self) -> bool:
        return self.default is None


@dataclass(frozen=True)
class Block:
    name: str
    doc: str
    params: tuple[Param, ...] = field(default_factory=tuple)
    timing: str = "always"  # "always" | "event" | "range": how the code panel highlights it
    once: bool = True  # may only be called once per script

    def param(self, name: str) -> Param | None:
        return next((p for p in self.params if p.name == name), None)


def _t(name, default=None, doc=""):
    return Param(name, "time", default, doc=doc)


def _n(name, default, lo, hi, doc=""):
    return Param(name, "number", default, lo, hi, doc=doc)


BLOCKS: dict[str, Block] = {b.name: b for b in [
    Block("template", "The set and its colours. Must be the first call.", (
        Param("name", "choice", None, choices=TEMPLATES, doc="which set piece"),
        Param("palette", "choice", "auto", choices=("auto",) + PALETTES, doc="colour scheme; auto = the template's own"),
    )),
    Block("spin", "Turn the record.", (_n("rpm", 100 / 3, 0, 78, "turns per minute"),)),
    Block("ripples", "A ring travels from the label to the rim on each beat.", (
        Param("on", "choice", "beats", choices=("beats", "downbeats"), doc="every beat or every bar"),
        _n("strength", 1.0, 0, 2, "how bright and deep the rings are"),
    )),
    Block("lamp", "The desk lamp breathes with loudness and kicks on beats.", (
        _n("pulse", 0.2, 0, 1, "kick on each beat"),
        _n("breathe", 0.25, 0, 1, "follow loudness"),
    )),
    Block("flash", "A burst of light over the whole room.", (
        _t("at", doc="when"), _n("strength", 1.0, 0, 2, "how bright"),
    ), timing="event", once=False),
    Block("snowfall", "Snow drifts down through the room.", (
        _n("density", 0.5, 0, 1, "how much snow"), _t("start", 0.0), _t("end", "end"),
    ), timing="range"),
    Block("snow_cover", "Snow settles on the record, thickening from start to full.", (
        _t("start", 0.0), _t("full", doc="when the record is fully white"),
    ), timing="range"),
    Block("melt", "The snow cover melts away again and the snowfall stops.", (
        _t("start", doc="melt begins"), _t("end", "end", doc="melt is complete"),
    ), timing="range"),
    Block("trees", "A ring of small pine trees standing on the record.", (
        Param("count", "int", 5, 1, 9, doc="how many trees"),
    )),
    Block("lamp_post", "A street lamp on the record that lights up.", (
        _t("on", doc="when the light comes on"),
    ), timing="event"),
    Block("figure", "A small figure on the record.", (
        _t("appear", doc="when it appears"),
        Param("pose", "choice", "standing", choices=("standing", "lying"), doc="how it is placed"),
    ), timing="event"),
    Block("ball", "A metal ball falls and lands on the record.", (
        _t("land", doc="when it hits the record"),
    ), timing="event"),
    Block("liquid", "The vinyl behaves like liquid: wider, deeper ripples.", (
        _n("strength", 1.0, 0, 2, "how liquid"),
    )),
    Block("streak", "A glowing trail that follows the groove from the edge inward.", (
        _t("start", doc="when the trail starts"),
        Param("color", "choice", "gold", choices=("gold", "red", "cyan", "violet"), doc="trail colour"),
    ), timing="event"),
    Block("rose", "A rose on the label grows from a bud and opens.", (
        _t("bud", 0.0, doc="when the bud appears"), _t("bloom", doc="when it is fully open"),
    ), timing="range"),
    Block("petals", "Petals fall from the rose and drift across the record.", (
        _t("start", doc="first petal falls"), Param("count", "int", 10, 1, 24, doc="how many petals"),
    ), timing="event"),
]}

# Time values a script can read, and time functions it can call.
TIME_NAMES = {
    "start": "the first frame (0 s)",
    "end": "the last frame",
    "drop": "the drop; if the segment has none, the bar line with the biggest jump in loudness",
}
TIME_FUNCS = {
    "beat": "beat(n): time of beat n (counting from 1)",
    "bar": "bar(n): time bar n starts (counting from 1)",
    "beats": "beats(k): the length of k beats, to add or subtract",
    "bars": "bars(k): the length of k bars",
    "section": 'section("B").start: where a section with that label starts (or .end, where it ends)',
}
