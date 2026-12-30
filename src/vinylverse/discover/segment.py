"""Trend-based segment choices for an uploaded song.

hook   find the song's synced lyrics on LRCLIB (matched to the upload's
       length, so the times fit this recording), find the hook, and steer
       the segment to the start of a chorus
sound  the user knows where the trending sound starts ("0:42"): open the
       segment there

The hook's words stay internal: reasons only say that the lyrics' hook was
used and how often it comes back.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..audio.segment import Anchor
from ..lyrics import lrclib
from ..lyrics.lrclib import LyricsError
from .hooks import find_hook

SEGMENT_MODES = ("auto", "hook")


@dataclass
class HookResult:
    anchors: list[Anchor] = field(default_factory=list)
    note: str = ""  # what happened, for the user


def hook_anchors(title: str, artist: str, duration: float, fetch=None) -> HookResult:
    """Where the hook's choruses start in this recording, or no anchors and the reason why."""
    if not title or not artist:
        return HookResult(note="finding the hook needs the song's title and artist; picked the segment from the audio")
    try:
        lyrics = (fetch or lrclib.fetch)(title, artist, duration=duration)
    except LyricsError as exc:
        return HookResult(note=f"couldn't look up the lyrics ({exc}); picked the segment from the audio")
    if lyrics is None or lyrics.instrumental or not lyrics.synced:
        why = "is instrumental" if lyrics and lyrics.instrumental else "has no timed lyrics on LRCLIB"
        return HookResult(note=f"the song {why}; picked the segment from the audio")
    if lyrics.lines[-1].start > duration + 5:
        return HookResult(note="the lyrics' timing doesn't fit this recording; picked the segment from the audio")
    hook = find_hook(lyrics.lines)
    if hook is None:
        return HookResult(note="no line repeats in the lyrics; picked the segment from the audio")
    label = f"lyrics hook (comes back {hook.count} times)"
    return HookResult([Anchor(t, label) for t in hook.starts if t < duration],
                      f"found the hook: {len(hook.starts)} choruses")


def parse_clock(text: str) -> float:
    """'42', '42.5', '0:42' or '1:02.5' -> seconds."""
    text = str(text).strip()
    try:
        if ":" in text:
            minutes, seconds = text.split(":", 1)
            value = int(minutes) * 60 + float(seconds)
        else:
            value = float(text)
    except ValueError:
        raise ValueError(f"'{text}' isn't a time; use seconds (42) or minutes:seconds (0:42)") from None
    if value < 0:
        raise ValueError("a time can't be negative")
    return value
