"""The song brief: what the director knows about the song, in plain words.

Built from timing.json plus anything the user adds (title, artist, lyrics,
a style hint). Times are given in clip seconds and bars, the units a scene
script uses.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

LYRICS_LIMIT = 1500  # characters sent to the model
SUNG_LIMIT = 16  # timed lines listed for the clip
BARS = " ▁▂▃▄▅▆▇█"


@dataclass
class SongInfo:
    title: str = ""
    artist: str = ""
    lyrics: str = ""
    hint: str = ""


def make_brief(timing: dict, info: SongInfo) -> str:
    seg = timing["segment"]
    dur = float(seg["duration"])
    bpm = float(timing["bpm"])
    downs = timing.get("downbeats", [])
    lines = []

    name = f'"{info.title}"' if info.title else "An untitled song"
    lines.append(f"Song: {name}" + (f" by {info.artist}" if info.artist else ""))
    lines.append(
        f"Clip: {dur:.1f} s, taken from {_clock(seg['start'])}–{_clock(seg['end'])} of the song. "
        f"{bpm:.0f} BPM, {len(timing.get('beats', []))} beats, {len(downs)} bars. Picked because: {seg.get('reason', '-')}."
    )
    lines.append(f"Tempo feel: {_tempo_word(bpm)}.")

    drop = timing.get("drop")
    if drop is not None:
        lines.append(f"Drop: at {drop:.2f} s (bar {_bar_of(drop, downs)}). Use `drop` in the script.")
    else:
        lines.append("Drop: none detected. `drop` in a script means the bar line with the biggest jump in loudness.")

    lines.append("Sections (same letter = sounds alike):")
    for s in timing.get("sections", []):
        lines.append(f"  {s['label']}  {s['start']:6.2f}–{s['end']:6.2f} s  bars {_bar_of(s['start'], downs)}–"
                     f"{max(_bar_of(s['start'], downs), _bar_of(s['end'] - 1e-3, downs))}  energy {_level(s['energy'])} "
                     f"({s['energy']:.2f})")

    per_bar = _energy_per_bar(timing)
    if per_bar:
        lines.append("Loudness per bar, left to right: " + "".join(BARS[min(8, int(e * 8.999))] for e in per_bar)
                     + f"  ({_arc(per_bar)})")

    sung = timing.get("lyrics") or []
    if sung:
        lines.append("Sung during the clip (clip seconds; for timing moments to words, never to quote):")
        for line in sung[:SUNG_LIMIT]:
            lines.append(f"  {line['start']:6.2f} s  {line['text']}")
        if len(sung) > SUNG_LIMIT:
            lines.append(f"  ... and {len(sung) - SUNG_LIMIT} more lines")

    if info.hint:
        lines.append(f"Style the user asked for: {info.hint}")
    lyrics = info.lyrics.strip()
    if lyrics:
        cut = lyrics[:LYRICS_LIMIT]
        more = " [...]" if len(lyrics) > LYRICS_LIMIT else ""
        lines.append("Lyrics (for meaning and imagery; never quote them in the script):")
        lines.append(cut + more)
    else:
        lines.append("No lyrics given: go by the title, tempo and energy.")
    return "\n".join(lines)


def _clock(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}"


def _bar_of(t: float, downs: list[float]) -> int:
    return max(1, int(np.searchsorted(np.asarray(downs), t + 1e-6)))


def _tempo_word(bpm: float) -> str:
    if bpm < 80:
        return "slow"
    if bpm < 105:
        return "relaxed, mid-tempo"
    if bpm < 130:
        return "upbeat"
    if bpm < 155:
        return "fast"
    return "very fast (or tracked at double time)"


def _level(e: float) -> str:
    return "low" if e < 0.35 else "medium" if e < 0.65 else "high"


def _energy_per_bar(timing: dict) -> list[float]:
    energy = np.asarray(timing.get("energy", []), dtype=float)
    fps = float(timing.get("fps", 30))
    downs = list(timing.get("downbeats", []))
    if not len(energy) or len(downs) < 2:
        return []
    edges = downs + [len(energy) / fps]
    out = []
    for a, b in zip(edges[:-1], edges[1:]):
        seg = energy[int(a * fps):max(int(a * fps) + 1, int(b * fps))]
        out.append(float(seg.mean()) if len(seg) else 0.0)
    return out


def _arc(per_bar: list[float]) -> str:
    third = max(1, len(per_bar) // 3)
    start, end = np.mean(per_bar[:third]), np.mean(per_bar[-third:])
    peak = int(np.argmax(per_bar)) + 1
    if end - start > 0.15:
        shape = "builds up"
    elif start - end > 0.15:
        shape = "winds down"
    else:
        shape = "stays level"
    return f"{shape}; loudest at bar {peak}"
