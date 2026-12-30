"""Pick the 15-30 s part of a song a clip is built around.

Every candidate window starts and ends on a bar line. Windows score higher
when they are loud, contain a drop with a few bars of build-up before it,
and start where a repeated section (usually the chorus) starts. Anchors
(such as where the lyrics' hook starts) outweigh all of that: a window
that opens on the bar line at or just before an anchor wins. The user can
override the choice; their start and end are snapped to bar lines.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .beats import BeatGrid
from .energy import EnergyCurves
from .structure import Structure, bar_edges

MIN_SECONDS, MAX_SECONDS, TARGET_SECONDS = 15.0, 30.0, 20.0
LEAD_IN_BARS = (2, 6)  # a drop scores best this many bars after the window starts


ANCHOR_BONUS = 1.0  # more than a drop (0.6), so a known trending part beats a merely loud one


@dataclass
class Anchor:
    time: float  # seconds into the song
    label: str  # why it matters, for the segment's reason


@dataclass
class Segment:
    start: float
    end: float
    reason: str

    @property
    def duration(self) -> float:
        return self.end - self.start


def _window(bars: np.ndarray) -> tuple[float, int | None]:
    """The bar length, and the number of bars a window spans: whole 4-bar phrases closest to the target."""
    period = float(np.median(np.diff(bars)))
    lengths = [n for n in range(1, len(bars)) if MIN_SECONDS <= n * period <= MAX_SECONDS]
    if not lengths:
        return period, None
    return period, min(lengths, key=lambda n: (n % 4 != 0, abs(n * period - TARGET_SECONDS)))


def pick_segment(grid: BeatGrid, structure: Structure, curves: EnergyCurves, duration: float,
                 anchors: list[Anchor] | None = None) -> Segment:
    bars = bar_edges(grid, duration)
    period, n_bars = _window(bars)
    if n_bars is None:
        end = min(duration, MAX_SECONDS)
        return Segment(0.0, end, "song is shorter than one full window")

    label_count: dict[str, int] = {}
    for sec in structure.sections:
        label_count[sec.label] = label_count.get(sec.label, 0) + 1
    starts = {round(sec.start, 3): sec.label for sec in structure.sections}

    best, best_score, best_reason = None, -np.inf, ""
    for i in range(len(bars) - n_bars):
        a, b = float(bars[i]), float(bars[i + n_bars])
        score = curves.window_mean(a, b)
        reason = "loudest stretch"
        drop = next((d for d in structure.drops
                     if a + LEAD_IN_BARS[0] * period - 1e-3 <= d <= a + LEAD_IN_BARS[1] * period + 1e-3), None)
        if drop is not None:
            score += 0.6
            reason = f"drop at {_clock(drop)} with {round((drop - a) / period)} bars of build-up"
        label = starts.get(round(a, 3))
        if label is not None:
            score += 0.15
            if label_count.get(label, 0) > 1:
                score += 0.2
                if drop is None:
                    reason = f"repeated section {label} starting at {_clock(a)}"
        anchor = next((x for x in anchors or () if a - 1e-3 <= x.time <= a + period + 1e-3), None)
        if anchor is not None:
            score += ANCHOR_BONUS
            reason = f"{anchor.label} at {_clock(anchor.time)}"
        if score > best_score + 1e-9:
            best, best_score, best_reason = (a, b), score, reason
    return Segment(best[0], best[1], best_reason)


def start_at(grid: BeatGrid, duration: float, time: float, label: str) -> Segment:
    """A window that opens on the bar line at or just before a given moment (a known trending part)."""
    if not 0 <= time < duration:
        raise ValueError(f"{time:.1f} s is outside the song (0 to {duration:.1f} s)")
    bars = bar_edges(grid, duration)
    _, n_bars = _window(bars)
    i = max(0, int(np.searchsorted(bars, time + 1e-3, side="right")) - 1)
    if n_bars is None:
        return Segment(0.0, min(duration, MAX_SECONDS), "song is shorter than one full window")
    i = min(i, len(bars) - 1 - n_bars)
    return Segment(float(bars[i]), float(bars[i + n_bars]), f"{label} at {_clock(time)}")


def snap_segment(grid: BeatGrid, duration: float, start: float, end: float) -> Segment:
    """A user-chosen window, moved to the nearest bar lines."""
    if end <= start:
        raise ValueError("segment end must be after its start")
    bars = bar_edges(grid, duration)
    a = float(bars[np.argmin(np.abs(bars - start))])
    b = float(bars[np.argmin(np.abs(bars - end))])
    if b <= a:
        b = float(bars[min(len(bars) - 1, int(np.argmin(np.abs(bars - a))) + 1)])
    return Segment(a, b, "chosen by user, snapped to bar lines")


def _clock(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}"
