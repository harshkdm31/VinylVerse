"""Song structure: section boundaries, repeated-section labels and drops.

Everything is measured per bar (downbeat to downbeat), so boundaries always
fall on bar lines. A boundary is where the bars after it sound different
from the bars before it, in harmony (chroma), timbre (MFCC) and loudness.
Sections that sound alike share a letter (A, B, ...), so a repeated chorus
is recognisable. A drop is a bar line where loudness jumps up sharply.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import librosa
import numpy as np

from .beats import BeatGrid
from .energy import EnergyCurves
from .ingest import Audio

MIN_SECTION_BARS = 4
CONTEXT_BARS = 4  # bars compared on each side: a whole 4-bar chord loop, so loops don't look like changes
DROP_MIN_RISE = 0.25  # as a share of the loudest bar
DROP_MIN_LEVEL = 0.75
DROP_CONTEXT_BARS = 2


@dataclass
class SongSection:
    start: float
    end: float
    label: str  # same letter = sounds alike
    energy: float  # mean loudness 0..1


@dataclass
class Structure:
    sections: list[SongSection]
    drops: list[float] = field(default_factory=list)  # strongest first

    @property
    def drop(self) -> float | None:
        return self.drops[0] if self.drops else None


def analyse_structure(audio: Audio, grid: BeatGrid, curves: EnergyCurves) -> Structure:
    bars = _bar_edges(grid, audio.duration)
    if len(bars) < 2 * MIN_SECTION_BARS + 1:
        return Structure([SongSection(0.0, audio.duration, "A", curves.window_mean(0, audio.duration))])

    feats = _bar_features(audio, bars, curves)
    loud = np.array([curves.window_mean(bars[i], bars[i + 1]) for i in range(len(bars) - 1)])
    drops = _drops(bars, loud)
    # A drop always starts a section, so it is a boundary even if harmony stays the same.
    forced = [int(np.argmin(np.abs(bars - d))) for d in drops]
    cuts = _pick_boundaries(_novelty(feats), forced)
    edges = [0] + cuts + [len(bars) - 1]

    sections = []
    for a, b in zip(edges[:-1], edges[1:]):
        start = 0.0 if a == 0 else float(bars[a])
        end = audio.duration if b == len(bars) - 1 else float(bars[b])
        sections.append(SongSection(start, end, "", curves.window_mean(start, end)))
    _label(sections, [feats[a:b].mean(axis=0) for a, b in zip(edges[:-1], edges[1:])])
    return Structure(sections, drops)


def _bar_edges(grid: BeatGrid, duration: float) -> np.ndarray:
    """Downbeats, extended backwards to the start of the song and closed at the end."""
    downs = grid.downbeats[grid.downbeats < duration]
    if not len(downs):
        return np.array([0.0, duration])
    period = 4 * grid.beat_period
    lead = np.arange(downs[0] - period, -0.25 * period, -period)[::-1]  # bars the tracker skipped
    return np.concatenate([lead, downs, [min(duration, downs[-1] + period)]])


def _bar_features(audio: Audio, bars: np.ndarray, curves: EnergyCurves) -> np.ndarray:
    """One feature row per bar: harmony, timbre and loudness, each z-scored."""
    y, sr, hop = audio.samples, audio.sr, 512
    chroma = librosa.feature.chroma_stft(y=y, sr=sr, hop_length=hop, n_fft=4096)
    mfcc = librosa.feature.mfcc(y=y, sr=sr, hop_length=hop, n_mfcc=13)[1:]  # drop overall level
    frames = librosa.time_to_frames(bars, sr=sr, hop_length=hop)
    rows = []
    for i in range(len(bars) - 1):
        a, b = frames[i], max(frames[i] + 1, frames[i + 1])
        rows.append(np.concatenate([
            chroma[:, a:b].mean(axis=1),
            mfcc[:, a:b].mean(axis=1),
            [curves.window_mean(bars[i], bars[i + 1])],
        ]))
    f = np.array(rows)
    groups = [slice(0, 12), slice(12, 24), slice(24, 25)]  # weight the three kinds equally
    for g in groups:
        block = f[:, g]
        block = (block - block.mean(axis=0)) / (block.std(axis=0) + 1e-6)
        f[:, g] = block / np.sqrt(block.shape[1])
    return f


def _novelty(feats: np.ndarray) -> np.ndarray:
    """Difference between the bars before and after each bar line."""
    n, k = len(feats), CONTEXT_BARS
    nov = np.zeros(n + 1)
    for i in range(k, n - k + 1):
        nov[i] = np.linalg.norm(feats[i:i + k].mean(axis=0) - feats[i - k:i].mean(axis=0))
    return nov


def _pick_boundaries(novelty: np.ndarray, forced: list[int] | None = None) -> list[int]:
    """Forced bar lines, then the strongest others, all at least MIN_SECTION_BARS apart."""
    n = len(novelty) - 1
    floor = novelty[novelty > 0].mean() if (novelty > 0).any() else np.inf
    picked: list[int] = sorted(set(forced or []))
    for i in np.argsort(novelty)[::-1]:
        if novelty[i] < floor:
            break
        if i < MIN_SECTION_BARS or n - i < MIN_SECTION_BARS:
            continue
        if all(abs(i - j) >= MIN_SECTION_BARS for j in picked):
            picked.append(int(i))
    return sorted(picked)


def _label(sections: list[SongSection], means: list[np.ndarray], same: float = 0.6) -> None:
    """Give sections that sound alike the same letter."""
    letters: list[np.ndarray] = []
    scale = np.median([np.linalg.norm(a - b) for i, a in enumerate(means) for b in means[i + 1:]] or [1.0])
    for sec, m in zip(sections, means):
        dists = [np.linalg.norm(m - ref) / (scale + 1e-9) for ref in letters]
        if dists and min(dists) < same:
            sec.label = chr(ord("A") + int(np.argmin(dists)))
        else:
            letters.append(m)
            sec.label = chr(ord("A") + len(letters) - 1)


def _drops(bars: np.ndarray, loud: np.ndarray) -> list[float]:
    """Bar lines where loudness jumps up, strongest first."""
    k = DROP_CONTEXT_BARS
    loud = loud / max(float(loud.max()), 1e-6)
    found = []
    for i in range(k, len(loud) - k + 1):
        before, after = loud[i - k:i].mean(), loud[i:i + k].mean()
        if after - before >= DROP_MIN_RISE and after >= DROP_MIN_LEVEL:
            found.append((after - before, float(bars[i])))
    found.sort(reverse=True)
    out: list[float] = []
    period = float(np.median(np.diff(bars)))
    for _, t in found:  # keep one drop per jump, not its neighbouring bars
        if all(abs(t - o) >= MIN_SECTION_BARS * period - 1e-6 for o in out):
            out.append(t)
    return out
