"""Sandboxed test render: try a draft script on a few small frames first.

The script runs in a separate Python process, in an empty temporary folder,
with a time limit, a memory cap and an 8 MB cap on any file it writes, so a script that hangs, eats memory or crashes the
renderer costs a retry, not the whole job. The scene language interpreter
never executes the script as code, so these limits guard against renderer
bugs and runaway work rather than against the script itself.

Run as ``python -m vinylverse.director.sandbox``: reads a JSON job on stdin,
writes a JSON result on stdout.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

TIMEOUT = 60.0  # seconds for the whole test render
MEMORY = 2 * 1024 ** 3  # bytes of address space
FILE_SIZE = 8 * 1024 ** 2  # bytes; libraries need small temporary files, nothing needs big ones
SCALE = 0.25


@dataclass
class RenderCheck:
    ok: bool
    problems: list[str] = field(default_factory=list)
    frames: list[dict] = field(default_factory=list)  # per sampled frame: t, brightness, motion
    seconds: float = 0.0


def sample_times(timing: dict) -> list[float]:
    """Moments worth checking: the start, the build, around the drop, later, the end."""
    dur = float(timing["segment"]["duration"])
    drop = timing.get("drop")
    times = [0.0, dur * 0.25, dur * 0.75, max(0.0, dur - 0.05)]
    if drop is not None:
        times += [max(0.0, drop - 0.1), min(dur, drop + 0.2)]
    else:
        times.append(dur * 0.5)
    return sorted(set(round(t, 3) for t in times))


def test_render(script: str, timing: dict, timeout: float = TIMEOUT) -> RenderCheck:
    job = json.dumps({"script": script, "timing": timing, "times": sample_times(timing), "scale": SCALE})
    package_root = str(Path(__file__).resolve().parents[2])  # the folder that holds vinylverse/
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=os.pathsep.join(filter(None, [package_root, os.environ.get("PYTHONPATH", "")])))
    start = time.perf_counter()
    try:
        with tempfile.TemporaryDirectory(prefix="vinylverse-sandbox-") as workdir:
            proc = subprocess.run([sys.executable, "-m", "vinylverse.director.sandbox"], input=job.encode(),
                                  capture_output=True, timeout=timeout, cwd=workdir,
                                  env=dict(env, TMPDIR=workdir, HOME=workdir), preexec_fn=_limits(timeout))
    except subprocess.TimeoutExpired:
        return RenderCheck(False, [f"the test render took longer than {timeout:.0f} s; simplify the scene"],
                           seconds=time.perf_counter() - start)
    seconds = time.perf_counter() - start
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        last = err[-1] if err else f"exit code {proc.returncode}"
        if "MemoryError" in last or proc.returncode in (-9, 137):
            last = "the test render ran out of memory; simplify the scene"
        return RenderCheck(False, [f"the test render failed: {last}"], seconds=seconds)
    try:
        result = json.loads(proc.stdout.decode("utf-8"))
    except json.JSONDecodeError:
        return RenderCheck(False, ["the test render returned nothing readable"], seconds=seconds)
    return RenderCheck(result["ok"], result["problems"], result["frames"], seconds)


def _limits(timeout: float):
    if sys.platform == "win32":  # pragma: no cover - no resource module; the timeout still applies
        return None

    def apply() -> None:
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (int(timeout) + 5, int(timeout) + 10))
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
        resource.setrlimit(resource.RLIMIT_FSIZE, (FILE_SIZE, FILE_SIZE))
    return apply


def _work(job: dict) -> dict:
    import numpy as np

    from ..clock import Clock
    from ..lang.check import ScriptError
    from ..render import FrameSpec, Grid
    from ..scenes import load_scene, render_spec

    clock = Clock.from_dict(job["timing"])
    try:
        spec = load_scene(job["script"], clock)
    except ScriptError as exc:
        return {"ok": False, "problems": [str(p) for p in exc.problems], "frames": []}
    grid = Grid(FrameSpec().scaled(job["scale"]))
    frames, problems, prev = [], [], None
    for t in job["times"]:
        canvas = render_spec(grid, spec, clock, t)
        lum = canvas.lum
        if not (np.isfinite(lum).all() and np.isfinite(canvas.color).all()):
            problems.append(f"the frame at {t:.2f} s has invalid values")
            continue
        motion = float(np.abs(lum - prev).mean()) if prev is not None else 0.0
        frames.append({"t": t, "brightness": float(lum.mean()), "motion": motion})
        prev = lum
    if frames and max(f["brightness"] for f in frames) < 0.02:
        problems.append("every test frame is black")
    return {"ok": not problems, "problems": problems, "frames": frames}


if __name__ == "__main__":
    sys.stdout.write(json.dumps(_work(json.loads(sys.stdin.read()))))
