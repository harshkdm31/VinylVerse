"""Review a draft scene: valid scripts can still make a weak or unusable clip.

Errors send the draft back to the director; warnings are kept in the
report. Checks use the script, the song's timing and the sandbox's
test-render stats.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass

from ..clock import Clock
from ..lang.run import drop_time
from ..lang.spec import SceneSpec
from .sandbox import RenderCheck

SET_PIECE_BLOCKS = {
    "snow_diorama": {"snowfall", "snow_cover", "trees", "lamp_post", "figure"},
    "liquid_groove": {"ball", "liquid", "streak"},
    "bloom": {"rose", "petals"},
}
MOTION_FLOOR = 0.002
NOTE_LIMIT = 60
QUOTE_WORDS = 6  # this many lyric words in a row counts as quoting


@dataclass
class Issue:
    level: str  # "error" or "warning"
    message: str

    def __str__(self) -> str:
        return self.message


def review(spec: SceneSpec, clock: Clock, check: RenderCheck | None = None, lyrics: str = "") -> list[Issue]:
    issues: list[Issue] = []
    err = lambda m: issues.append(Issue("error", m))  # noqa: E731
    warn = lambda m: issues.append(Issue("warning", m))  # noqa: E731

    if not spec.has("spin"):
        err("the record never turns: add spin()")
    if not spec.has("ripples"):
        err("the beat isn't visible: add ripples()")

    beat = clock.period
    if clock.drop is not None:
        drop = drop_time(clock)
        starts = [_start(e, clock.duration) for e in spec.effects]
        if not any(s is not None and abs(s - drop) <= beat + 1e-6 for s in starts):
            err(f"nothing happens at the drop ({drop:.2f} s): start a moment there, e.g. flash(at=drop)")

    if check is not None and len(check.frames) > 1 and max(f["motion"] for f in check.frames[1:]) < MOTION_FLOOR:
        err("the test frames barely change: the scene looks frozen")

    wanted = SET_PIECE_BLOCKS.get(spec.template, set())
    if wanted and not any(spec.has(b) for b in wanted):
        warn(f"{spec.template} uses none of its own pieces ({', '.join(sorted(wanted))})")

    n = len(spec.effects)
    if n < 4:
        warn(f"only {n} blocks: the scene may feel empty")
    elif n > 14:
        warn(f"{n} blocks: the scene may feel crowded")

    events = sorted(s for s in (_start(e, clock.duration) for e in spec.effects if e.block.timing == "event")
                    if s is not None)
    for i in range(len(events)):
        together = [t for t in events if 0 <= t - events[i] < beat]
        if len(together) >= 4:
            warn(f"{len(together)} moments within one beat at {events[i]:.2f} s: spread them out")
            break
    for e in spec.effects:
        s = _start(e, clock.duration)
        if e.block.timing == "event" and s is not None and s > clock.duration - 0.5:
            warn(f"line {e.line}: {e.name} happens in the last half second, where it can't be seen")

    for line, note in _notes(spec.source):
        if len(note) > NOTE_LIMIT:
            warn(f"line {line}: notes should be one short line (under {NOTE_LIMIT} characters)")
    quoted = _quotes(spec.source, lyrics)
    if quoted:
        err(f"the script quotes the lyrics (\"{quoted}\"): describe images instead of quoting")
    return issues


def errors(issues: list[Issue]) -> list[str]:
    return [i.message for i in issues if i.level == "error"]


def _start(effect, duration: float) -> float | None:
    window = effect.window(duration)
    return window[0] if window else None


def _notes(source: str) -> list[tuple[int, str]]:
    out = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return out
    for node in tree.body:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            out.append((node.lineno, node.value.value.strip()))
    for i, line in enumerate(source.splitlines(), 1):
        if line.lstrip().startswith("#"):
            out.append((i, line.lstrip("# ").strip()))
    return out


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def _quotes(source: str, lyrics: str) -> str:
    """The first run of QUOTE_WORDS lyric words found in the script's notes, or ''."""
    if not lyrics.strip():
        return ""
    lyric = _words(lyrics)
    shingles = {tuple(lyric[i:i + QUOTE_WORDS]) for i in range(len(lyric) - QUOTE_WORDS + 1)}
    for _, note in _notes(source):
        words = _words(note)
        for i in range(len(words) - QUOTE_WORDS + 1):
            if tuple(words[i:i + QUOTE_WORDS]) in shingles:
                return " ".join(words[i:i + QUOTE_WORDS])
    return ""
