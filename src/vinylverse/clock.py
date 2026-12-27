"""Scene-side view of a timing sheet.

Scenes never use raw seconds for musical events. They ask the clock: how far
into the current beat are we, how hard did the last beat hit, how loud is it
now, have we passed the drop. The clock reads ``timing.json`` as written by
the audio stage (see ``vinylverse.audio.timing``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class Clock:
    duration: float
    fps: float
    bpm: float
    beats: np.ndarray
    downbeats: np.ndarray
    drop: float | None
    sections: list[dict]
    energy: np.ndarray
    bands: dict[str, np.ndarray]

    @classmethod
    def from_dict(cls, t: dict) -> "Clock":
        return cls(
            duration=float(t["segment"]["duration"]),
            fps=float(t["fps"]),
            bpm=float(t["bpm"]),
            beats=np.asarray(t["beats"], dtype=np.float64),
            downbeats=np.asarray(t["downbeats"], dtype=np.float64),
            drop=t.get("drop"),
            sections=list(t.get("sections", [])),
            energy=np.asarray(t["energy"], dtype=np.float32),
            bands={k: np.asarray(v, dtype=np.float32) for k, v in t.get("bands", {}).items()},
        )

    @classmethod
    def load(cls, path: str | Path) -> "Clock":
        return cls.from_dict(json.loads(Path(path).read_text()))

    # --- frames -------------------------------------------------------------

    @property
    def n_frames(self) -> int:
        return int(round(self.duration * self.fps))

    def frame_time(self, i: int) -> float:
        return i / self.fps

    # --- beats --------------------------------------------------------------

    @property
    def period(self) -> float:
        """Length of one beat in seconds."""
        return 60.0 / self.bpm

    def last_beat(self, t: float, which: str = "beats") -> float | None:
        """Time of the most recent beat (or downbeat) at or before t."""
        arr = getattr(self, which)
        i = int(np.searchsorted(arr, t + 1e-9)) - 1
        return float(arr[i]) if i >= 0 else None

    def since_beat(self, t: float, which: str = "beats") -> float:
        """Seconds since the last beat; before the first beat, seconds since t = 0."""
        b = self.last_beat(t, which)
        return t - b if b is not None else t + self.period

    def beat_phase(self, t: float) -> float:
        """How far through the current beat, 0..1."""
        return min(1.0, self.since_beat(t) / self.period)

    def pulse(self, t: float, decay: float = 0.12, which: str = "beats") -> float:
        """1.0 on a beat, falling off exponentially (``decay`` seconds to drop to ~37%)."""
        return float(np.exp(-self.since_beat(t, which) / decay))

    def beat_index(self, t: float) -> int:
        """Number of beats that have happened up to t (0 before the first)."""
        return int(np.searchsorted(self.beats, t + 1e-9))

    # --- loudness -----------------------------------------------------------

    def energy_at(self, t: float) -> float:
        return self._sample(self.energy, t)

    def band_at(self, name: str, t: float) -> float:
        return self._sample(self.bands[name], t) if name in self.bands else self.energy_at(t)

    def _sample(self, curve: np.ndarray, t: float) -> float:
        if not len(curve):
            return 0.0
        x = min(max(t * self.fps, 0.0), len(curve) - 1.0)
        i = int(x)
        j = min(i + 1, len(curve) - 1)
        return float(curve[i] + (curve[j] - curve[i]) * (x - i))

    # --- structure ----------------------------------------------------------

    def section_at(self, t: float) -> dict | None:
        for s in self.sections:
            if s["start"] <= t < s["end"]:
                return s
        return self.sections[-1] if self.sections and t >= self.sections[-1]["end"] else None

    def since_drop(self, t: float) -> float | None:
        """Seconds since the drop, or None before it (or if there is none)."""
        if self.drop is None or t < self.drop:
            return None
        return t - self.drop
