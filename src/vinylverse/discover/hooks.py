"""Find a song's hook in its synced lyrics: the part that repeats.

The part of a song that trends on short-video apps is nearly always the
hook, and the hook is the lyric that comes back most often. Lines are
compared loosely (case, punctuation, "oh"s and repeated words don't
matter), and each repeat is traced back to where its block of repeated
lines starts, so the segment opens at the start of the chorus rather than
halfway through it. The lyrics only give times here; their words are
never shown.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from ..lyrics.lines import LyricLine

FILLER = {"oh", "ooh", "ah", "yeah", "hey", "la", "na", "mm", "uh", "woah", "whoa"}
MIN_WORDS = 2
BACKTRACK_LINES = 4  # a chorus block starts at most this many lines before its hook line


@dataclass
class Hook:
    line: str  # the hook line, as written in the lyrics
    count: int  # how many times it comes back
    starts: list[float]  # where each repeat's block of repeated lines starts, in song time

    def as_dict(self) -> dict:
        return {"line": self.line, "count": self.count, "starts": [round(t, 3) for t in self.starts]}


def normalise(text: str) -> str:
    words = [w for w in re.sub(r"[^\w\s']", " ", text.lower()).replace("'", "").split() if w not in FILLER]
    out: list[str] = []
    for w in words:  # "go go go go" and "go go" are the same line
        if not (len(out) >= 1 and out[-1] == w):
            out.append(w)
    return " ".join(out)


def _same(a: str, b: str) -> bool:
    return a == b or (min(len(a), len(b)) >= 12 and SequenceMatcher(None, a, b).ratio() >= 0.85)


def find_hook(lines: list[LyricLine]) -> Hook | None:
    """The most repeated line and where each repeat's chorus block starts, or None if nothing repeats."""
    norm = [normalise(l.text) for l in lines]
    groups: list[list[int]] = []  # indexes of lines that say the same thing
    for i, text in enumerate(norm):
        if len(text.split()) < MIN_WORDS:
            continue
        for group in groups:
            if _same(norm[group[0]], text):
                group.append(i)
                break
        else:
            groups.append([i])
    group_of = {i: n for n, g in enumerate(groups) for i in g}
    if not any(len(g) >= 2 for g in groups):
        return None
    # Most repeats wins; ties go to the longer line (more likely the hook than a short echo).
    best = max((g for g in groups if len(g) >= 2), key=lambda g: (len(g), len(norm[g[0]]), -g[0]))

    def repeats_in_step(i: int, k: int) -> bool:
        """Line i-k comes back k lines before another repeat of the hook too: it's part of the chorus."""
        n = group_of.get(i - k)
        return n is not None and any(o != i and group_of.get(o - k) == n for o in best)

    starts = []
    for i in best:
        k = 0
        while i - (k + 1) >= 0 and k + 1 <= BACKTRACK_LINES and repeats_in_step(i, k + 1):
            k += 1
        start = lines[i - k].start
        if not starts or start - starts[-1] > 1.0:
            starts.append(start)
    return Hook(lines[best[0]].text.strip(), len(best), starts)
