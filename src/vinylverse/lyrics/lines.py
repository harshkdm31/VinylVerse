"""Lyric lines with times, and the LRC format synced-lyrics sources use.

An LRC line looks like ``[01:02.50] some words``; a line can carry several
time tags (a repeated chorus). Times here are seconds in the full song;
``for_segment`` turns them into clip time, matching timing.json.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

_TAG = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
_META = re.compile(r"^\[[a-zA-Z]+:.*\]$")  # [ar:Artist], [ti:Title], [offset:+250] ...
_OFFSET = re.compile(r"^\[offset:\s*([+-]?\d+)\]$", re.I)


@dataclass
class LyricLine:
    start: float
    end: float
    text: str

    def as_dict(self) -> dict:
        return {k: round(v, 3) if isinstance(v, float) else v for k, v in asdict(self).items()}


def parse_lrc(text: str, song_end: float | None = None) -> list[LyricLine]:
    """Timed lines from LRC text, sorted. A line ends where the next one starts."""
    offset = 0.0
    stamped: list[tuple[float, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = _OFFSET.match(line)
        if m:
            offset = int(m.group(1)) / 1000.0  # positive offset means lyrics come earlier
            continue
        if _META.match(line) and not _TAG.match(line):
            continue
        tags = list(_TAG.finditer(line))
        if not tags or tags[0].start() != 0:
            continue
        words = line[tags[-1].end():].strip()
        for tag in tags:
            mm, ss, frac = tag.group(1), tag.group(2), tag.group(3) or "0"
            t = int(mm) * 60 + int(ss) + int(frac) / (10 ** len(frac)) - offset
            stamped.append((max(0.0, t), words))
    stamped.sort(key=lambda x: x[0])
    lines = []
    for i, (t, words) in enumerate(stamped):
        nxt = stamped[i + 1][0] if i + 1 < len(stamped) else (song_end if song_end is not None else t + 4.0)
        if words:  # empty lines only mark where the previous line ends
            lines.append(LyricLine(t, max(t, nxt), words))
    return lines


def looks_like_lrc(text: str) -> bool:
    """True if any line starts with a time tag like [01:02.50]."""
    return any(_TAG.match(line.strip()) for line in text.splitlines())


def for_segment(lines: list[LyricLine], start: float, end: float) -> list[LyricLine]:
    """Lines that overlap the segment, in clip time and clipped to it."""
    out = []
    for line in lines:
        if line.end > start and line.start < end:
            out.append(LyricLine(round(max(line.start, start) - start, 3), round(min(line.end, end) - start, 3),
                                 line.text))
    return out


def plain_text(lines: list[LyricLine]) -> str:
    return "\n".join(line.text for line in lines)
