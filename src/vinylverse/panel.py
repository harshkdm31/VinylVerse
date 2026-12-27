"""The code panel: the scene script, typed out under the scene as it plays.

It fills the bottom part of the frame. Text is typed in over most of the
clip, the cursor blinks on the beat, and once a line's moment comes (a
flash, the lamp post lighting, the ball landing) that line lights up.
A status bar shows the tempo, bar and beat.
"""

from __future__ import annotations

import io
import keyword
import tokenize
from dataclasses import dataclass

import cairocffi as cairo
import numpy as np

from .clock import Clock
from .lang.catalog import BLOCKS, TIME_FUNCS, TIME_NAMES
from .lang.spec import SceneSpec

FONT = "DejaVu Sans Mono"
TYPE_UNTIL = 0.8  # share of the clip over which the script is typed
TYPE_LEAD = 0.4  # a line is fully typed this many seconds before its moment
MAX_CPS = 90.0  # fastest typing, in characters per second

BG = (0.035, 0.035, 0.07)
BAR_BG = (0.07, 0.07, 0.12)
RULE = (0.18, 0.18, 0.30)
DIM = (0.36, 0.38, 0.52)
COLOURS = {
    "plain": (0.86, 0.86, 0.92),
    "block": (0.45, 0.85, 1.00),
    "time": (1.00, 0.70, 0.35),
    "string": (0.62, 0.92, 0.55),
    "number": (0.82, 0.62, 1.00),
    "doc": (0.52, 0.56, 0.72),
    "keyword": (1.00, 0.45, 0.65),
}


@dataclass
class _Run:
    text: str
    kind: str


def _highlight(source: str) -> list[list[_Run]]:
    """Split each line into coloured runs. Falls back to plain text on odd input."""
    lines = source.splitlines() or [""]
    runs: list[list[_Run]] = [[] for _ in lines]
    cursor = [(1, 0)]

    def emit(row: int, col: int, text: str, kind: str) -> None:
        # Fill any gap (spaces) since the last token on this row first.
        last_row, last_col = cursor[0]
        if last_row == row and col > last_col:
            runs[row - 1].append(_Run(lines[row - 1][last_col:col], "plain"))
        runs[row - 1].append(_Run(text, kind))
        cursor[0] = (row, col + len(text))

    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type in (tokenize.NEWLINE, tokenize.NL, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER):
                cursor[0] = (tok.end[0] + (1 if tok.type in (tokenize.NEWLINE, tokenize.NL) else 0), 0)
                continue
            (r0, c0), (r1, _) = tok.start, tok.end
            if tok.type == tokenize.STRING:
                kind = "doc" if tok.string.startswith(('"""', "'''")) else "string"
            elif tok.type == tokenize.COMMENT:
                kind = "doc"
            elif tok.type == tokenize.NUMBER:
                kind = "number"
            elif tok.type == tokenize.NAME:
                kind = ("block" if tok.string in BLOCKS else "time" if tok.string in TIME_NAMES or tok.string in TIME_FUNCS
                        else "keyword" if keyword.iskeyword(tok.string) else "plain")
            else:
                kind = "plain"
            for i, piece in enumerate(tok.string.split("\n")):
                emit(r0 + i, c0 if i == 0 else 0, piece, kind)
            if r1 > r0:
                cursor[0] = (r1, len(tok.string.split("\n")[-1]))
    except (tokenize.TokenError, IndentationError, IndexError):
        return [[_Run(line, "plain")] for line in lines]
    for i, line in enumerate(lines):  # trailing text the tokenizer skipped
        done = sum(len(r.text) for r in runs[i])
        if done < len(line):
            runs[i].append(_Run(line[done:], "plain"))
    return runs


class CodePanel:
    def __init__(self, spec: SceneSpec, clock: Clock, width: int, height: int,
                 accent: tuple[float, float, float] = (1.0, 0.62, 0.38), name: str = "scene.py"):
        self.spec, self.clock = spec, clock
        self.width, self.height = width, height
        self.accent, self.name = accent, name
        self.lines = spec.source.splitlines() or [""]
        self.runs = _highlight(spec.source)
        self.total = sum(len(line) + 1 for line in self.lines)
        k = height / 640.0  # sizes are designed for the full 1080x640 panel
        self.font_size = 19 * k
        self.line_h = 27 * k
        self.bar_h = 46 * k
        self.pad = 18 * k
        self.char_w = self._advance()
        self.gutter = self.pad + 3 * self.char_w + self.pad
        self.visible = max(1, int((height - self.bar_h - 2 * self.pad) // self.line_h))
        self._schedule = self._plan_typing()

    def _advance(self) -> float:
        surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 8, 8)
        ctx = cairo.Context(surf)
        ctx.select_font_face(FONT)
        ctx.set_font_size(self.font_size)
        return ctx.text_extents("M")[4]

    # --- state at time t ----------------------------------------------------

    def _plan_typing(self) -> tuple[np.ndarray, np.ndarray]:
        """Typing schedule as (times, characters typed), so lines appear before their moment.

        Each timed line gets a deadline (its moment minus TYPE_LEAD). Typing
        never goes faster than MAX_CPS, so early deadlines are pushed back as
        little as needed (faster for short clips); the rest finishes by TYPE_UNTIL.
        """
        ends = np.cumsum([len(line) + 1 for line in self.lines])  # chars typed when each line is done
        # Short clips type faster, so the whole script still fits.
        self.cps = max(MAX_CPS, self.total / max(TYPE_UNTIL * self.clock.duration, 1e-3))
        marks = []
        for e in self.spec.effects:
            window = e.window(self.clock.duration)
            if window:
                marks.append((int(ends[e.line - 1]), window[0] - TYPE_LEAD))
        end_time = max(TYPE_UNTIL * self.clock.duration, self.total / self.cps)
        marks.append((self.total, end_time))
        marks.sort()
        # A later line can't be due before an earlier one: walk back and pull deadlines earlier.
        chars = [m[0] for m in marks]
        times = [m[1] for m in marks]
        for i in range(len(times) - 2, -1, -1):
            times[i] = min(times[i], times[i + 1])
        # ...and typing can't outrun MAX_CPS: walk forward and push deadlines later.
        prev_c, prev_t = 0, 0.0
        for i, c in enumerate(chars):
            times[i] = max(times[i], prev_t + (c - prev_c) / self.cps)
            prev_c, prev_t = c, times[i]
        return np.array([0.0] + times), np.array([0] + chars, dtype=float)

    def typed(self, t: float) -> int:
        """How many characters are on screen at time t."""
        times, chars = self._schedule
        return int(min(self.total, np.interp(t, times, chars)))

    def active_lines(self, t: float) -> set[int]:
        """1-based lines whose moment is now."""
        out = set()
        for e in self.spec.effects:
            window = e.window(self.clock.duration)
            if window and window[0] <= t <= window[1]:
                out.add(e.line)
        return out

    def status(self, t: float) -> str:
        c = self.clock
        bar = int(np.searchsorted(c.downbeats, t + 1e-9))
        last_down = c.last_beat(t, "downbeats")
        beat = int(np.searchsorted(c.beats, t + 1e-9) - np.searchsorted(c.beats, (last_down or 0) - 1e-9)) \
            if last_down is not None else 0
        return f"{c.bpm:.0f} BPM   bar {max(bar, 0):>2}   beat {max(min(beat, 4), 0)}   {t:5.2f} s"

    # --- drawing ------------------------------------------------------------

    def render(self, t: float) -> np.ndarray:
        surf = cairo.ImageSurface(cairo.FORMAT_RGB24, self.width, self.height)
        ctx = cairo.Context(surf)
        opts = cairo.FontOptions()
        opts.set_antialias(cairo.ANTIALIAS_GRAY)
        ctx.set_font_options(opts)
        ctx.select_font_face(FONT)
        ctx.set_font_size(self.font_size)

        ctx.set_source_rgb(*BG)
        ctx.paint()
        self._status_bar(ctx, t)

        typed = self.typed(t)
        cur_line, cur_col = self._position(typed)
        top = max(0, cur_line - self.visible + 2) if typed < self.total else self._scroll_for_active(t)
        active = self.active_lines(t)
        baseline0 = self.bar_h + self.pad + self.line_h * 0.75
        remaining = typed
        for i, line in enumerate(self.lines):
            shown = min(len(line), max(0, remaining))
            remaining -= len(line) + 1
            row = i - top
            if row < 0 or row >= self.visible or i > cur_line:
                continue
            y = baseline0 + row * self.line_h
            lit = (i + 1) in active and shown == len(line)
            if lit:
                ctx.set_source_rgba(*self.accent, 0.16)
                ctx.rectangle(0, y - self.line_h * 0.75, self.width, self.line_h)
                ctx.fill()
                ctx.set_source_rgb(*self.accent)
                ctx.rectangle(0, y - self.line_h * 0.75, 4, self.line_h)
                ctx.fill()
            ctx.set_source_rgb(*(self.accent if lit else DIM))
            num = str(i + 1)
            ctx.move_to(self.pad + (3 - len(num)) * self.char_w, y)
            ctx.show_text(num)
            self._line(ctx, i, shown, y)

        if typed < self.total or self.clock.beat_phase(t) < 0.5:  # cursor blinks on the beat once typing ends
            row = cur_line - top
            if 0 <= row < self.visible:
                y = baseline0 + row * self.line_h
                ctx.set_source_rgb(*self.accent)
                ctx.rectangle(self.gutter + cur_col * self.char_w, y - self.line_h * 0.62,
                              self.char_w * 0.6, self.line_h * 0.78)
                ctx.fill()

        surf.flush()
        buf = np.frombuffer(surf.get_data(), np.uint8).reshape(self.height, surf.get_stride() // 4, 4)
        return buf[:, : self.width, [2, 1, 0]].copy()  # BGRx -> RGB

    def _status_bar(self, ctx, t: float) -> None:
        ctx.set_source_rgb(*BAR_BG)
        ctx.rectangle(0, 0, self.width, self.bar_h)
        ctx.fill()
        ctx.set_source_rgb(*RULE)
        ctx.rectangle(0, self.bar_h - 1, self.width, 1)
        ctx.fill()
        y = self.bar_h * 0.64
        for k, colour in enumerate(((1.0, 0.37, 0.34), (1.0, 0.75, 0.25), (0.35, 0.85, 0.45))):
            ctx.set_source_rgb(*colour)
            ctx.arc(self.pad + 6 + k * 20 * self.height / 640, self.bar_h / 2, 5.5 * self.height / 640, 0, 2 * np.pi)
            ctx.fill()
        ctx.set_source_rgb(*COLOURS["plain"])
        ctx.move_to(self.pad + 80 * self.height / 640, y)
        ctx.show_text(self.name)
        text = self.status(t)
        ctx.set_source_rgb(*DIM)
        ctx.move_to(self.width - self.pad - len(text) * self.char_w, y)
        ctx.show_text(text)

    def _line(self, ctx, i: int, shown: int, y: float) -> None:
        x = self.gutter
        left = shown
        for run in self.runs[i]:
            if left <= 0:
                break
            piece = run.text[:left]
            left -= len(piece)
            ctx.set_source_rgb(*COLOURS[run.kind])
            ctx.move_to(x, y)
            ctx.show_text(piece)
            x += len(piece) * self.char_w

    def _position(self, typed: int) -> tuple[int, int]:
        """0-based line and column of the cursor after ``typed`` characters."""
        left = typed
        for i, line in enumerate(self.lines):
            if left <= len(line):
                return i, left
            left -= len(line) + 1
        return len(self.lines) - 1, len(self.lines[-1])

    def _scroll_for_active(self, t: float) -> int:
        active = sorted(self.active_lines(t))
        last = len(self.lines) - self.visible
        if last <= 0:
            return 0
        target = (active[-1] - 1 - self.visible // 2) if active else last
        return int(min(max(target, 0), last))
