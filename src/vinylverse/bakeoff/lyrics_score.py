"""How accurate is a lyrics source? Compare it with lyrics checked by hand.

word error rate   edits (insert, delete, change a word) needed to turn the
                  heard words into the true ones, divided by the number of
                  true words. 0 is perfect; 0.3 means about 3 words in 10 wrong.
timing            for each true line, the matching found line (most shared
                  words), and how far apart their start times are.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

import numpy as np

from ..lyrics.lrclib import Lyrics

MATCH_OVERLAP = 0.5  # share of words two lines must share to count as the same line


@dataclass
class LyricsScore:
    wer: float
    reference_words: int
    lines_matched: float | None = None  # share of true lines found (synced sources only)
    median_offset: float | None = None  # seconds between matched line starts
    within_half_second: float | None = None  # share of true lines found and within 0.5 s

    def as_dict(self) -> dict:
        return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in asdict(self).items()}


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", text.lower().replace("’", "'"))


def word_error_rate(reference: list[str], hypothesis: list[str]) -> float:
    if not reference:
        return 0.0 if not hypothesis else 1.0
    prev = np.arange(len(hypothesis) + 1)
    for i, ref_word in enumerate(reference, 1):
        cur = np.empty_like(prev)
        cur[0] = i
        same = np.array([h == ref_word for h in hypothesis], dtype=bool)
        sub = prev[:-1] + ~same  # change (or keep) a word
        dele = prev[1:] + 1  # drop a true word
        for j in range(1, len(prev)):
            cur[j] = min(sub[j - 1], dele[j - 1], cur[j - 1] + 1)  # or insert an extra word
        prev = cur
    return float(prev[-1]) / len(reference)


def score(reference: Lyrics, found: Lyrics | None) -> LyricsScore:
    ref_words = words(reference.text)
    if found is None or found.instrumental:
        return LyricsScore(1.0 if ref_words else 0.0, len(ref_words),
                           0.0 if reference.synced else None, None, 0.0 if reference.synced else None)
    result = LyricsScore(word_error_rate(ref_words, words(found.text)), len(ref_words))
    if reference.synced and found.synced:
        offsets = []
        for line in reference.lines:
            target = set(words(line.text))
            if not target:
                continue
            best = max(found.lines, key=lambda f: _overlap(target, set(words(f.text))) - 1e-3 * abs(f.start - line.start))
            if _overlap(target, set(words(best.text))) >= MATCH_OVERLAP:
                offsets.append(abs(best.start - line.start))
            else:
                offsets.append(None)
        hits = [o for o in offsets if o is not None]
        n = max(1, len(offsets))
        result.lines_matched = len(hits) / n
        result.median_offset = float(np.median(hits)) if hits else None
        result.within_half_second = sum(1 for o in hits if o <= 0.5) / n
    return result


def _overlap(a: set[str], b: set[str]) -> float:
    return len(a & b) / max(1, len(a | b))
