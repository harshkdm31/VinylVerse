"""Energy curves sampled at the video frame rate.

``energy`` is overall loudness; ``low``, ``mid`` and ``high`` are the bass,
mid-range and treble bands. Each curve is normalised to 0..1 against the
song itself (5th percentile -> 0, 99th -> 1), so scenes can use the values
directly: a ripple height, a light level, a particle count.

The bands stand in for separated stems (drums, bass, vocals). Stem
separation with Demucs is planned, but it needs PyTorch and much more
compute, so it is left out until a scene needs it.
"""

from __future__ import annotations

from dataclasses import dataclass

import librosa
import numpy as np

from .ingest import Audio

BANDS = {"low": (20.0, 150.0), "mid": (150.0, 2000.0), "high": (2000.0, 11025.0)}


@dataclass
class EnergyCurves:
    fps: float
    energy: np.ndarray
    low: np.ndarray
    mid: np.ndarray
    high: np.ndarray

    def __len__(self) -> int:
        return len(self.energy)

    def window_mean(self, start: float, end: float, curve: str = "energy") -> float:
        c = getattr(self, curve)
        a, b = int(start * self.fps), max(int(start * self.fps) + 1, int(end * self.fps))
        return float(c[a:b].mean())


def energy_curves(audio: Audio, fps: float = 30.0, smooth: float = 0.05) -> EnergyCurves:
    """Loudness and band energy, one value per video frame."""
    y, sr = audio.samples, audio.sr
    hop = int(round(sr / fps))
    n_frames = int(np.ceil(len(y) / hop))

    rms = librosa.feature.rms(y=y, frame_length=hop * 2, hop_length=hop, center=True)[0]
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop, center=True)) ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)

    curves = {"energy": _normalise(librosa.power_to_db(rms ** 2, ref=1.0))}
    for name, (lo, hi) in BANDS.items():
        band = S[(freqs >= lo) & (freqs < hi)].sum(axis=0)
        curves[name] = _normalise(librosa.power_to_db(band + 1e-10, ref=1.0))

    k = max(1, int(round(smooth * fps)))
    out = {name: _fit(_smooth(c, k), n_frames) for name, c in curves.items()}
    return EnergyCurves(fps=fps, **out)


def _normalise(db: np.ndarray) -> np.ndarray:
    lo, hi = np.percentile(db, [5, 99])
    if hi - lo < 1e-6:
        return np.zeros_like(db, dtype=np.float32)
    return np.clip((db - lo) / (hi - lo), 0.0, 1.0).astype(np.float32)


def _smooth(x: np.ndarray, k: int) -> np.ndarray:
    if k <= 1:
        return x
    kernel = np.ones(k, dtype=np.float32) / k
    return np.convolve(np.pad(x, (k // 2, k - 1 - k // 2), mode="edge"), kernel, mode="valid")


def _fit(x: np.ndarray, n: int) -> np.ndarray:
    if len(x) >= n:
        return x[:n].astype(np.float32)
    return np.pad(x, (0, n - len(x)), mode="edge").astype(np.float32)
