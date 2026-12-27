"""Tempo, beats and downbeats.

Beats come from librosa's dynamic-programming beat tracker on an onset
envelope. Downbeats (beat 1 of each bar) are found by testing the four
possible bar phases and keeping the one whose beats carry the most bass
attack and harmonic change, since chords and kicks tend to land on beat 1.
"""

from __future__ import annotations

from dataclasses import dataclass

import librosa
import numpy as np

from .ingest import Audio

HOP = 256  # ~11.6 ms at 22.05 kHz
BEATS_PER_BAR = 4


@dataclass
class BeatGrid:
    bpm: float
    beats: np.ndarray  # seconds
    downbeats: np.ndarray  # seconds, a subset of beats

    @property
    def beat_period(self) -> float:
        return 60.0 / self.bpm

    def bar_starts(self) -> np.ndarray:
        return self.downbeats


def track_beats(audio: Audio, tempo_scale: float = 1) -> BeatGrid:
    """Find tempo, beats and downbeats.

    Like any beat tracker, this can lock onto half or double the real tempo
    (80 instead of 160 BPM). It is most reliable between about 85 and 150 BPM.
    ``tempo_scale`` is the manual fix: 2 doubles the beat grid, 0.5 halves it.
    """
    y, sr = audio.samples, audio.sr
    onset = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP, aggregate=np.median)
    _, frames = librosa.beat.beat_track(onset_envelope=onset, sr=sr, hop_length=HOP, tightness=120, trim=False)
    if len(frames) < 2 * BEATS_PER_BAR:
        raise ValueError("not enough rhythmic content to find a beat")
    beats = _refine(librosa.frames_to_time(frames, sr=sr, hop_length=HOP), onset, sr)
    if tempo_scale == 2:
        mids = (beats[:-1] + beats[1:]) / 2
        merged = np.empty(len(beats) + len(mids))
        merged[0::2], merged[1::2] = beats, mids
        beats = _refine(merged, onset, sr)
    elif tempo_scale == 0.5:
        beats = beats[::2]
    elif tempo_scale != 1:
        raise ValueError("tempo_scale must be 0.5, 1 or 2")
    bpm = 60.0 / float(np.median(np.diff(beats)))
    phase = _downbeat_phase(y, sr, beats)
    return BeatGrid(bpm=round(bpm, 2), beats=beats, downbeats=beats[phase::BEATS_PER_BAR])


def _refine(beats: np.ndarray, onset: np.ndarray, sr: int, window: float = 0.035) -> np.ndarray:
    """Snap each beat to the strongest onset within +-window seconds."""
    times = librosa.frames_to_time(np.arange(len(onset)), sr=sr, hop_length=HOP)
    out = beats.copy()
    for i, b in enumerate(beats):
        lo, hi = np.searchsorted(times, [b - window, b + window])
        if hi > lo:
            out[i] = times[lo + int(np.argmax(onset[lo:hi]))]
    return out


def _downbeat_phase(y: np.ndarray, sr: int, beats: np.ndarray) -> int:
    """Which of the four beat positions is beat 1 of the bar."""
    mel = librosa.feature.melspectrogram(y=y, sr=sr, hop_length=HOP, n_mels=64, fmax=8000)
    low = librosa.onset.onset_strength(S=librosa.power_to_db(mel[:6]), sr=sr, hop_length=HOP)
    chroma = librosa.feature.chroma_stft(y=y, sr=sr, hop_length=HOP, n_fft=4096)
    n = min(len(low), chroma.shape[1])
    frames = np.clip(librosa.time_to_frames(beats, sr=sr, hop_length=HOP), 0, n - 1)

    bass = low[frames]
    # Harmonic change: distance between the chroma in the half beat before and after each beat.
    half = max(1, int(np.median(np.diff(frames)) // 2))
    change = np.array([
        np.linalg.norm(np.median(chroma[:, f:min(n, f + half)], axis=1)
                       - np.median(chroma[:, max(0, f - half):max(1, f)], axis=1))
        for f in frames
    ])

    score = _z(bass) + _z(change)
    totals = [score[p::BEATS_PER_BAR].mean() for p in range(BEATS_PER_BAR)]
    return int(np.argmax(totals))


def _z(x: np.ndarray) -> np.ndarray:
    s = x.std()
    return (x - x.mean()) / s if s > 0 else np.zeros_like(x)
