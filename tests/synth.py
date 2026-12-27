"""Synthetic songs with known timing, for testing the audio analysis.

Real songs can't live in the repo, so tests generate their own: drums, bass
and chords at a chosen tempo, laid out in sections of different energy and
harmony. Every beat, downbeat, section start and the drop are known exactly.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

SR = 22050

# Chord roots and thirds/fifths as MIDI notes, one chord per bar.
PROGRESSIONS = {
    "A": [(48, 52, 55), (45, 48, 52), (41, 45, 48), (43, 47, 50)],  # C  Am F  G
    "B": [(41, 45, 48), (43, 47, 50), (52, 55, 59), (45, 48, 52)],  # F  G  Em Am
    "C": [(50, 53, 57), (50, 53, 57), (43, 47, 50), (43, 47, 50)],  # Dm Dm G  G
}


@dataclass
class Section:
    name: str
    bars: int
    energy: float  # 0..1: how many instruments play and how loud
    harmony: str = "A"  # key into PROGRESSIONS


@dataclass
class Song:
    samples: np.ndarray
    sr: int
    bpm: float
    beats: np.ndarray
    downbeats: np.ndarray
    section_starts: list[float]
    sections: list[Section]
    drop: float | None = None
    extras: dict = field(default_factory=dict)

    @property
    def duration(self) -> float:
        return len(self.samples) / self.sr


def edm_structure() -> list[Section]:
    """Intro, verse, build, drop (the loudest), breakdown, drop again."""
    return [
        Section("intro", 4, 0.25, "A"),
        Section("verse", 8, 0.5, "A"),
        Section("build", 4, 0.65, "C"),
        Section("drop", 8, 1.0, "B"),
        Section("break", 4, 0.3, "A"),
        Section("drop2", 8, 1.0, "B"),
    ]


def make_song(bpm: float = 124.0, sections: list[Section] | None = None, sr: int = SR,
              seed: int = 0, drop_section: str | None = "drop") -> Song:
    sections = sections or edm_structure()
    rng = np.random.default_rng(seed)
    beat = 60.0 / bpm
    total_bars = sum(s.bars for s in sections)
    n = int((total_bars * 4 * beat + 1.0) * sr)
    out = np.zeros(n, dtype=np.float32)

    beats, downbeats, starts = [], [], []
    drop = None
    t0 = 0.0
    for sec in sections:
        starts.append(t0)
        if sec.name == drop_section and drop is None:
            drop = t0
        prog = PROGRESSIONS[sec.harmony]
        e = sec.energy
        for bar in range(sec.bars):
            bar_t = t0 + bar * 4 * beat
            downbeats.append(bar_t)
            chord = prog[bar % len(prog)]
            _add(out, sr, bar_t, _pad(chord, 4 * beat, sr) * (0.10 + 0.08 * e))
            if e >= 0.3:
                _add(out, sr, bar_t, _bass(chord[0] - 12, 4 * beat, beat, sr) * (0.12 + 0.12 * e))
            if bar == 0 and e >= 0.6:
                _add(out, sr, bar_t, _crash(sr, rng) * 0.25 * e)
            for b in range(4):
                bt = bar_t + b * beat
                beats.append(bt)
                accent = 1.0 if b == 0 else 0.75
                if e >= 0.8 or b in (0, 2):  # four-on-the-floor only when loud
                    _add(out, sr, bt, _kick(sr) * (0.30 + 0.45 * e) * accent)
                if e >= 0.45 and b in (1, 3):
                    _add(out, sr, bt, _snare(sr, rng) * (0.15 + 0.25 * e))
                if e >= 0.3:
                    for half in (0.0, 0.5):
                        _add(out, sr, bt + half * beat, _hat(sr, rng) * (0.03 + 0.07 * e))
        t0 += sec.bars * 4 * beat

    out /= max(1e-6, float(np.max(np.abs(out))))
    out *= 0.9
    return Song(out, sr, bpm, np.array(beats), np.array(downbeats), starts, sections, drop)


def write_wav(song: Song, path) -> str:
    import soundfile as sf

    sf.write(str(path), song.samples, song.sr)
    return str(path)


# --- instruments -----------------------------------------------------------

def _midi_hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def _env(n: int, sr: int, decay: float) -> np.ndarray:
    return np.exp(-np.arange(n) / (decay * sr)).astype(np.float32)


def _kick(sr: int) -> np.ndarray:
    n = int(0.3 * sr)
    t = np.arange(n) / sr
    f = 45 + 90 * np.exp(-t * 30)
    return (np.sin(2 * np.pi * np.cumsum(f) / sr) * _env(n, sr, 0.09)).astype(np.float32)


def _snare(sr: int, rng) -> np.ndarray:
    n = int(0.2 * sr)
    t = np.arange(n) / sr
    noise = rng.standard_normal(n) * _env(n, sr, 0.05)
    body = np.sin(2 * np.pi * 190 * t) * _env(n, sr, 0.03)
    return (0.7 * noise + 0.5 * body).astype(np.float32)


def _hat(sr: int, rng) -> np.ndarray:
    n = int(0.05 * sr)
    noise = np.diff(rng.standard_normal(n + 1))  # crude high-pass
    return (noise * _env(n, sr, 0.012)).astype(np.float32)


def _crash(sr: int, rng) -> np.ndarray:
    n = int(1.2 * sr)
    noise = np.diff(rng.standard_normal(n + 1))
    return (noise * _env(n, sr, 0.4)).astype(np.float32)


def _pad(chord, seconds: float, sr: int) -> np.ndarray:
    n = int(seconds * sr)
    t = np.arange(n) / sr
    sig = sum(np.sin(2 * np.pi * _midi_hz(m + 12) * t) for m in chord) / len(chord)
    fade = np.minimum(1.0, np.minimum(t / 0.05, (seconds - t) / 0.05))
    return (sig * fade).astype(np.float32)


def _bass(root: int, seconds: float, beat: float, sr: int) -> np.ndarray:
    n = int(seconds * sr)
    t = np.arange(n) / sr
    tone = np.sign(np.sin(2 * np.pi * _midi_hz(root) * t)) * 0.6 + np.sin(2 * np.pi * _midi_hz(root) * t)
    pulse = np.exp(-((t % (beat / 2)) / (beat * 0.3)))
    return (tone * pulse * 0.5).astype(np.float32)


def _add(out: np.ndarray, sr: int, at: float, sig: np.ndarray) -> None:
    i = int(round(at * sr))
    if i >= len(out):
        return
    j = min(len(out), i + len(sig))
    out[i:j] += sig[: j - i]
