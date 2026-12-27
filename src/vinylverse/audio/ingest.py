"""Load an uploaded audio file into a clean mono signal.

Decoding goes through ffmpeg, so every format it reads works (MP3, WAV, M4A,
FLAC, OGG). The signal is mixed to mono, resampled to one rate for all
analysis, and peak-normalised. Files over the length cap are refused before
any decoding work is wasted on them.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SAMPLE_RATE = 22050  # enough for beat and structure analysis, and fast
MAX_SECONDS = 10 * 60
MIN_SECONDS = 15.0
ALLOWED_SUFFIXES = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}


class AudioError(ValueError):
    """The file can't be used: wrong type, too long, too short or unreadable."""


@dataclass
class Audio:
    samples: np.ndarray  # float32 mono, peak 0.98
    sr: int
    source: Path

    @property
    def duration(self) -> float:
        return len(self.samples) / self.sr

    def slice(self, start: float, end: float) -> "Audio":
        a, b = int(round(start * self.sr)), int(round(end * self.sr))
        return Audio(self.samples[a:b].copy(), self.sr, self.source)


def probe_duration(path: Path) -> float:
    """Length in seconds from the container metadata, without decoding."""
    out = _run([
        _ffprobe(), "-v", "error", "-show_entries", "format=duration",
        "-of", "json", str(path),
    ])
    try:
        return float(json.loads(out)["format"]["duration"])
    except (KeyError, ValueError, TypeError) as exc:
        raise AudioError(f"could not read the length of {path.name}") from exc


def load(path: str | Path, sr: int = SAMPLE_RATE) -> Audio:
    """Validate, decode, mix to mono, resample and normalise an audio file."""
    path = Path(path)
    if not path.is_file():
        raise AudioError(f"{path} does not exist")
    if path.suffix.lower() not in ALLOWED_SUFFIXES:
        raise AudioError(f"unsupported file type {path.suffix or '(none)'}; use one of "
                         + ", ".join(sorted(ALLOWED_SUFFIXES)))
    duration = probe_duration(path)
    if duration > MAX_SECONDS:
        raise AudioError(f"{path.name} is {duration / 60:.1f} min; the limit is {MAX_SECONDS // 60} min")
    if duration < MIN_SECONDS:
        raise AudioError(f"{path.name} is {duration:.1f} s; at least {MIN_SECONDS:.0f} s is needed")

    raw = _run_bytes([
        _ffmpeg(), "-v", "error", "-nostdin", "-i", str(path),
        "-ac", "1", "-ar", str(sr), "-f", "f32le", "-",
    ])
    samples = np.frombuffer(raw, dtype="<f4").astype(np.float32)
    if samples.size == 0:
        raise AudioError(f"{path.name} decoded to no audio")
    peak = float(np.max(np.abs(samples)))
    if peak < 1e-4:
        raise AudioError(f"{path.name} is silent")
    samples *= 0.98 / peak
    return Audio(samples, sr, path)


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise AudioError("ffmpeg is not installed or not on PATH")
    return exe


def _ffprobe() -> str:
    exe = shutil.which("ffprobe")
    if not exe:
        raise AudioError("ffprobe is not installed or not on PATH")
    return exe


def _run(cmd: list[str]) -> str:
    return _run_bytes(cmd).decode("utf-8", errors="replace")


def _run_bytes(cmd: list[str]) -> bytes:
    proc = subprocess.run(cmd, capture_output=True, timeout=120)
    if proc.returncode != 0:
        msg = proc.stderr.decode("utf-8", errors="replace").strip().splitlines()
        raise AudioError(f"ffmpeg could not read the file: {msg[-1] if msg else 'unknown error'}")
    return proc.stdout
