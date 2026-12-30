"""Run one job: analyse, find lyrics, choose or direct the scene, render, add sound.

Progress is reported across the whole job, so the front end can show a
single bar. As soon as the scene is chosen, one full-size frame (at the
drop) is saved as preview.png, so the user sees the idea long before the
render finishes.
"""

from __future__ import annotations

import json
import shutil
import time
import traceback
from collections.abc import Callable
from pathlib import Path

from .store import JobStore

# Share of the job's progress bar each stage takes, in order.
STAGES = {"analyse": (0.0, 0.15), "lyrics": (0.15, 0.22), "scene": (0.22, 0.40), "render": (0.40, 0.97),
          "finish": (0.97, 1.0)}
OUTPUTS = ("clip.mp4", "clip_silent.mp4", "preview.png", "scene.py", "plan.md", "timing.json", "director.json")


class JobFailed(RuntimeError):
    pass


def run_job(store: JobStore, job_id: str, connect: Callable | None = None) -> None:
    """Run a job to the end, recording progress and the outcome in the store. Never raises."""
    job = store.get(job_id)
    if job is None:
        return
    folder = store.folder(job_id)
    stage = "analyse"

    def at(name: str, frac: float = 0.0, message: str = "") -> None:
        nonlocal stage
        stage = name
        lo, hi = STAGES[name]
        store.update(job_id, status="running", stage=name, progress=round(lo + (hi - lo) * frac, 4),
                     message=message)

    try:
        opts = job.options
        at("analyse", 0, "analysing the song")
        timing = _analyse(store, job, folder, lambda msg: at("analyse", 0.1, msg))
        seg = timing["segment"]
        at("analyse", 1, f"{timing['bpm']:.0f} BPM, segment {seg['start']:.1f}-{seg['end']:.1f} s ({seg['reason']})")

        at("lyrics", 0, "looking for lyrics")
        _lyrics(folder, opts)

        at("scene", 0, "choosing the scene")
        _scene(folder, opts, connect, lambda msg: at("scene", 0.5, msg))
        _preview_frame(folder, opts)
        at("scene", 1, "preview ready")

        _render(folder, opts, lambda frac, msg: at("render", frac, msg))
        at("finish", 1, "done")
        store.update(job_id, status="done", stage="done", progress=1.0, finished=time.time())
    except Exception as exc:  # the job fails; the worker keeps going
        (folder / "error.log").write_text(traceback.format_exc())
        message = str(exc) if isinstance(exc, JobFailed) else f"{type(exc).__name__}: {exc}"
        store.update(job_id, status="failed", stage=stage, error=message, message=f"failed while {stage}",
                     finished=time.time())


def _analyse(store: JobStore, job, folder: Path, say: Callable[[str], None] = lambda m: None) -> dict:
    opts = job.options
    if job.parent:  # a regenerate or tweak reuses the parent's analysis and lyrics
        source = store.folder(job.parent)
        for name in ("timing.json", "segment.wav", "lyrics.txt"):
            if (source / name).exists():
                shutil.copy(source / name, folder / name)
        if (folder / "timing.json").exists():
            return json.loads((folder / "timing.json").read_text())
    import soundfile as sf

    from ..audio.ingest import AudioError
    from ..audio.timing import analyse, write_timing

    audio = folder / opts["audio"]
    try:
        steer = _steering(audio, opts, say)
        timing, segment = analyse(audio, start=opts.get("start"), end=opts.get("end"),
                                  tempo_scale=opts.get("tempo_scale", 1), **steer)
    except (AudioError, ValueError) as exc:
        raise JobFailed(str(exc)) from None
    write_timing(timing, folder / "timing.json")
    sf.write(str(folder / "segment.wav"), segment.samples, segment.sr)
    return timing


def _steering(audio: Path, opts: dict, say: Callable[[str], None]) -> dict:
    """Segment options for a known trending sound start, or for the hook from the synced lyrics."""
    if opts.get("start") is not None or opts.get("end") is not None:
        return {}
    if opts.get("sound_start") is not None:
        return {"sound_start": float(opts["sound_start"])}
    if opts.get("segment") != "hook":
        return {}
    from ..audio.ingest import probe_duration
    from ..discover.segment import hook_anchors

    say("looking for the hook in the synced lyrics")
    found = hook_anchors(opts.get("title", ""), opts.get("artist", ""), probe_duration(audio))
    say(found.note)
    return {"anchors": found.anchors}


def _lyrics(folder: Path, opts: dict) -> None:
    source = opts.get("lyrics_source", "none")
    if source in ("", "none") or (folder / "lyrics.txt").exists():
        return
    from ..lyrics.lrclib import LyricsError
    from ..lyrics.stage import attach, get_lyrics

    try:
        attach(folder, get_lyrics(source, folder, title=opts.get("title", ""), artist=opts.get("artist", "")))
    except (LyricsError, OSError):
        attach(folder, None)  # lyrics help the director but are never required


def _scene(folder: Path, opts: dict, connect: Callable | None, say: Callable[[str], None]) -> None:
    scene = opts.get("scene", "example:classic")
    if scene.startswith("example:"):
        from ..scenes import example

        (folder / "scene.py").write_text(example(scene.split(":", 1)[1]))
        return
    if scene != "director":
        raise JobFailed(f"unknown scene choice '{scene}'")

    import os

    from ..director import connect as default_connect
    from ..director.brief import SongInfo
    from ..director.cache import cache_key, cached_scene
    from ..director.direct import DirectorError, direct
    from ..director.llm import LLMError
    from ..director.report import write_direction, write_failure

    model = opts.get("model") or os.environ.get("VINYLVERSE_MODEL", "")
    if not model:
        raise JobFailed("no director model set: choose one or set VINYLVERSE_MODEL on the server")
    timing = json.loads((folder / "timing.json").read_text())
    lyrics = (folder / "lyrics.txt").read_text() if (folder / "lyrics.txt").exists() else ""
    info = SongInfo(opts.get("title", ""), opts.get("artist", ""), lyrics, opts.get("hint", ""))
    key = cache_key(timing, info, model)
    if not opts.get("redirect") and cached_scene(folder, key):
        return
    try:
        result = direct(timing, info, (connect or default_connect)(model), log=say)
    except (DirectorError, LLMError) as exc:
        if isinstance(exc, DirectorError):
            write_failure(exc, folder)
        raise JobFailed(f"the director couldn't write a usable scene: {exc}") from None
    write_direction(result, folder, key=key)


def _scene_parts(folder: Path, opts: dict, spec):
    from ..clock import Clock
    from ..panel import CodePanel
    from ..render import panel_size
    from ..scenes import load_scene
    from ..scenes.palettes import palette

    clock = Clock.load(folder / "timing.json")
    scene = load_scene((folder / "scene.py").read_text(), clock)
    name = opts.get("scene", "").split(":", 1)[-1] + ".py" if opts.get("scene", "").startswith("example:") else "scene.py"
    code = CodePanel(scene, clock, *panel_size(spec), accent=palette(scene.palette).ripple, name=name)
    return clock, scene, code


def _preview_frame(folder: Path, opts: dict) -> None:
    import cv2

    from ..glyphs import GlyphAtlas
    from ..lang.run import drop_time
    from ..render import FrameSpec, Grid, render_frame
    from ..scenes import render_spec

    spec = FrameSpec()
    clock, scene, code = _scene_parts(folder, opts, spec)
    t = min(clock.duration - 0.05, drop_time(clock) + 0.15)
    canvas = render_spec(Grid(spec), scene, clock, t)
    frame = render_frame(canvas.lum, canvas.color, GlyphAtlas.build(spec.cell_w, spec.cell_h), spec,
                         panel=code.render(t))
    cv2.imwrite(str(folder / "preview.png"), cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))


def _render(folder: Path, opts: dict, report: Callable[[float, str], None]) -> None:
    from ..render import FrameSpec
    from ..scenes import scripted
    from ..video import mux_audio, render_clip

    scale = float(opts.get("scale", 1.0))
    spec = FrameSpec() if scale == 1.0 else FrameSpec().scaled(scale)
    clock, scene, code = _scene_parts(folder, opts, spec)
    step = max(1, clock.n_frames // 40)

    def progress(i: int, n: int) -> None:
        if i % step == 0 or i == n:
            report(i / n, f"rendering frame {i} of {n}")

    report(0.0, f"rendering {clock.n_frames} frames")
    render_clip(clock, scripted(scene), folder / "clip_silent.mp4", spec, progress=progress, panel=code.render)
    mux_audio(folder / "clip_silent.mp4", folder / "segment.wav", folder / "clip.mp4")
