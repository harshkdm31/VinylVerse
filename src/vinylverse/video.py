"""Frame loop and MP4 encoding.

Frames are rendered one at a time and piped straight into ffmpeg as raw
RGB, so a clip never sits in memory. The video is encoded once, silent;
the version with sound copies that video stream and adds the audio, so the
two files are identical apart from the soundtrack.
"""

from __future__ import annotations

import shutil
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .clock import Clock
from .glyphs import GlyphAtlas
from .render import Canvas, FrameSpec, Grid, render_frame

Scene = Callable[[Grid, Clock, float], Canvas]


class VideoError(RuntimeError):
    pass


@dataclass
class RenderStats:
    frames: int
    seconds: float

    @property
    def ms_per_frame(self) -> float:
        return 1000.0 * self.seconds / max(1, self.frames)


class VideoWriter:
    """Pipe RGB frames into an H.264 MP4 (yuv420p, plays everywhere)."""

    def __init__(self, path: str | Path, width: int, height: int, fps: float, crf: int = 20,
                 preset: str = "veryfast"):
        if width % 2 or height % 2:
            raise VideoError("H.264 needs even frame sizes")
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.shape = (height, width, 3)
        cmd = [
            _ffmpeg(), "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", f"{fps}", "-i", "-",
            "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(self.path),
        ]
        self._proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    def write(self, frame: np.ndarray) -> None:
        if frame.shape != self.shape or frame.dtype != np.uint8:
            raise VideoError(f"frame must be uint8 {self.shape}, got {frame.dtype} {frame.shape}")
        try:
            self._proc.stdin.write(np.ascontiguousarray(frame).tobytes())
        except BrokenPipeError as exc:
            raise VideoError(self._error()) from exc

    def close(self) -> None:
        if self._proc.stdin and not self._proc.stdin.closed:
            self._proc.stdin.close()
        if self._proc.wait() != 0:
            raise VideoError(self._error())

    def __enter__(self) -> "VideoWriter":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is not None:
            self._proc.kill()
            self._proc.wait()
            return
        self.close()

    def _error(self) -> str:
        err = self._proc.stderr.read().decode("utf-8", errors="replace").strip() if self._proc.stderr else ""
        return f"ffmpeg failed: {err.splitlines()[-1] if err else 'unknown error'}"


def render_clip(clock: Clock, scene: Scene, out: str | Path, spec: FrameSpec | None = None,
                progress: Callable[[int, int], None] | None = None,
                panel: Callable[[float], np.ndarray] | None = None) -> RenderStats:
    """Render every frame of the clip with ``scene`` and encode a silent MP4.

    ``panel`` renders the area under the scene for time t (see CodePanel.render).
    """
    spec = spec or FrameSpec()
    atlas = GlyphAtlas.build(spec.cell_w, spec.cell_h)
    grid = Grid(spec)
    n = clock.n_frames
    start = time.perf_counter()
    with VideoWriter(out, spec.width, spec.height, clock.fps) as writer:
        for i in range(n):
            t = clock.frame_time(i)
            canvas = scene(grid, clock, t)
            writer.write(render_frame(canvas.lum, canvas.color, atlas, spec, panel=panel(t) if panel else None))
            if progress:
                progress(i + 1, n)
    return RenderStats(n, time.perf_counter() - start)


def mux_audio(video: str | Path, audio: str | Path, out: str | Path) -> Path:
    """Copy the video stream and add the audio as AAC, cut to the shorter of the two."""
    out = Path(out)
    proc = subprocess.run([
        _ffmpeg(), "-y", "-v", "error", "-i", str(video), "-i", str(audio),
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", str(out),
    ], capture_output=True)
    if proc.returncode != 0:
        msg = proc.stderr.decode("utf-8", errors="replace").strip().splitlines()
        raise VideoError(f"ffmpeg could not add the audio: {msg[-1] if msg else 'unknown error'}")
    return out


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise VideoError("ffmpeg is not installed or not on PATH")
    return exe
