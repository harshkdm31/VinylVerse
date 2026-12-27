"""SceneSpec: what a checked script turns into. Plain data, no code."""

from __future__ import annotations

from dataclasses import dataclass, field

from .catalog import BLOCKS, TEMPLATE_PALETTE


@dataclass
class Effect:
    name: str  # a block name from the catalog
    params: dict[str, object]  # times already resolved to seconds
    line: int  # 1-based line in the script, for errors and the code panel

    @property
    def block(self):
        return BLOCKS[self.name]

    def window(self, duration: float) -> tuple[float, float] | None:
        """When the code panel should highlight this line, or None if never."""
        timing = self.block.timing
        if timing == "event":
            t = next(float(v) for k, v in self.params.items() if self.block.param(k).kind == "time")
            return (t, t + 1.2)
        if timing == "range":
            times = [float(v) for k, v in self.params.items() if self.block.param(k).kind == "time"]
            return (min(times), max(times)) if times else (0.0, duration)
        return None


@dataclass
class SceneSpec:
    template: str
    palette: str
    effects: list[Effect] = field(default_factory=list)
    title: str = ""
    source: str = ""

    def get(self, name: str) -> Effect | None:
        return next((e for e in self.effects if e.name == name), None)

    def all(self, name: str) -> list[Effect]:
        return [e for e in self.effects if e.name == name]

    def has(self, name: str) -> bool:
        return self.get(name) is not None

    @staticmethod
    def resolve_palette(template: str, palette: str) -> str:
        return TEMPLATE_PALETTE[template] if palette == "auto" else palette
