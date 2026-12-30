"""The timing sheet: everything a scene needs to know about the clip's music.

``timing.json`` is the contract between the audio side and the visual side.
All times are in seconds from the start of the chosen segment, so a scene's
t = 0 is the first frame of the clip.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .beats import BeatGrid, track_beats
from .energy import EnergyCurves, energy_curves
from .ingest import Audio, load
from .segment import Anchor, Segment, pick_segment, snap_segment, start_at
from .structure import Structure, analyse_structure

SCHEMA_VERSION = 1


def build_timing(audio: Audio, grid: BeatGrid, structure: Structure, curves: EnergyCurves,
                 seg: Segment) -> dict:
    a, b = seg.start, seg.end

    def within(times) -> list[float]:
        t = np.asarray(times)
        return [round(float(x - a), 3) for x in t[(t >= a - 1e-3) & (t < b - 1e-3)]]

    f0, f1 = int(round(a * curves.fps)), int(round(b * curves.fps))
    drops = within(structure.drops)
    sections = [
        {"label": s.label, "start": round(max(s.start, a) - a, 3), "end": round(min(s.end, b) - a, 3),
         "energy": round(s.energy, 3)}
        for s in structure.sections if s.end > a and s.start < b
    ]
    return {
        "version": SCHEMA_VERSION,
        "source": audio.source.name if audio.source else None,
        "segment": {"start": round(a, 3), "end": round(b, 3), "duration": round(b - a, 3), "reason": seg.reason},
        "bpm": grid.bpm,
        "beats": within(grid.beats),
        "downbeats": within(grid.downbeats),
        "drop": min(drops) if drops else None,
        "sections": sections,
        "fps": curves.fps,
        "energy": _curve(curves.energy[f0:f1]),
        "bands": {name: _curve(getattr(curves, name)[f0:f1]) for name in ("low", "mid", "high")},
        "lyrics": [],  # filled in by the lyrics stage (M3)
    }


def analyse(path: str | Path, start: float | None = None, end: float | None = None,
            tempo_scale: float = 1, anchors: list[Anchor] | None = None,
            sound_start: float | None = None) -> tuple[dict, Audio]:
    """Full audio stage: load, analyse, pick (or snap) the segment, build the sheet.

    start/end choose the segment outright; sound_start opens it on a known moment (where a trending
    sound starts); anchors (such as hook starts) steer the automatic choice."""
    audio = load(path)
    grid = track_beats(audio, tempo_scale=tempo_scale)
    curves = energy_curves(audio)
    structure = analyse_structure(audio, grid, curves)
    if start is not None or end is not None:
        seg = snap_segment(grid, audio.duration, start or 0.0, end if end is not None else audio.duration)
    elif sound_start is not None:
        seg = start_at(grid, audio.duration, sound_start, "trending sound starts")
    else:
        seg = pick_segment(grid, structure, curves, audio.duration, anchors)
    return build_timing(audio, grid, structure, curves, seg), audio.slice(seg.start, seg.end)


def write_timing(timing: dict, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(timing, indent=1))
    return path


def _curve(x: np.ndarray) -> list[float]:
    return [round(float(v), 3) for v in x]
