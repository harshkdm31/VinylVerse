"""Command-line entry point: ``vinylverse <command>``."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import cv2

from .glyphs import GlyphAtlas
from .render import FrameSpec, Grid, render_frame
from .scenes import turntable_room


def render_still(spin: float = 0.0, scale: float = 1.0, bloom: bool = True, scene_only: bool = False):
    """Render one frame of the turntable room as an RGB uint8 array."""
    spec = FrameSpec() if scale == 1.0 else FrameSpec().scaled(scale)
    atlas = GlyphAtlas.build(spec.cell_w, spec.cell_h)
    canvas = turntable_room(Grid(spec), spin=spin)
    frame = render_frame(canvas.lum, canvas.color, atlas, spec, bloom=bloom)
    return frame[: spec.scene_height] if scene_only else frame


def _cmd_still(args: argparse.Namespace) -> int:
    start = time.perf_counter()
    frame = render_still(spin=args.spin, scale=args.scale, bloom=not args.no_glow, scene_only=args.scene_only)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(out), cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)):
        print(f"could not write {out}", file=sys.stderr)
        return 1
    ms = (time.perf_counter() - start) * 1000
    print(f"wrote {out} ({frame.shape[1]}x{frame.shape[0]}) in {ms:.0f} ms")
    return 0


def segment_steering(args: argparse.Namespace) -> dict:
    """analyse() options for --segment hook and --sound-start, with a line saying what was found."""
    from .discover.segment import hook_anchors, parse_clock

    if getattr(args, "sound_start", None):
        return {"sound_start": parse_clock(args.sound_start)}
    if getattr(args, "segment", "auto") != "hook" or args.start is not None or args.end is not None:
        return {}
    from .audio.ingest import probe_duration

    found = hook_anchors(args.title or "", args.artist or "", probe_duration(args.audio))
    print(found.note)
    return {"anchors": found.anchors}


def _add_segment_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--segment", choices=("auto", "hook"), default="auto",
                   help="auto: loudest part or drop; hook: the chorus, found from the song's synced lyrics "
                        "(needs --title and --artist)")
    p.add_argument("--sound-start", metavar="TIME",
                   help="where a trending sound starts, e.g. 0:42; the segment opens there")


def _cmd_analyze(args: argparse.Namespace) -> int:
    import soundfile as sf

    from .audio.ingest import AudioError
    from .audio.timing import analyse, write_timing

    start = time.perf_counter()
    try:
        steer = segment_steering(args)
        timing, segment_audio = analyse(args.audio, start=args.start, end=args.end, tempo_scale=args.tempo_scale,
                                        **steer)
    except (AudioError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    out = Path(args.out)
    write_timing(timing, out / "timing.json")
    sf.write(str(out / "segment.wav"), segment_audio.samples, segment_audio.sr)
    seg = timing["segment"]
    print(f"{timing['bpm']:.1f} BPM, segment {seg['start']:.2f}-{seg['end']:.2f} s ({seg['reason']})")
    print(f"wrote {out / 'timing.json'} and {out / 'segment.wav'} in {time.perf_counter() - start:.1f} s")
    return 0


def _cmd_clip(args: argparse.Namespace) -> int:
    import soundfile as sf

    from .audio.ingest import AudioError
    from .audio.timing import analyse, write_timing
    from .clock import Clock
    from .director.direct import DirectorError
    from .director.llm import LLMError
    from .lang.check import ScriptError
    from .lyrics.lrclib import LyricsError
    from .panel import CodePanel
    from .render import panel_size
    from .scenes import example, load_scene, scripted
    from .scenes.palettes import palette
    from .video import VideoError, mux_audio, render_clip

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    timing_path, segment_path = out / "timing.json", out / "segment.wav"
    try:
        if args.reuse and timing_path.exists() and segment_path.exists():
            print(f"reusing {timing_path} and {segment_path}")
        else:
            t0 = time.perf_counter()
            steer = segment_steering(args)
            timing, segment = analyse(args.audio, start=args.start, end=args.end, tempo_scale=args.tempo_scale,
                                      **steer)
            write_timing(timing, timing_path)
            sf.write(str(segment_path), segment.samples, segment.sr)
            seg = timing["segment"]
            print(f"analysed in {time.perf_counter() - t0:.1f} s: {timing['bpm']:.1f} BPM, "
                  f"segment {seg['start']:.2f}-{seg['end']:.2f} s ({seg['reason']})")

        clock = Clock.load(timing_path)
        spec = FrameSpec() if args.scale == 1.0 else FrameSpec().scaled(args.scale)
        if args.lyrics_source:
            run_lyrics(out, args.lyrics_source, args.title, args.artist)
        if args.director:
            print("directing:")
            args.script = str(run_director(out, args))
        source, script_name = _script_source(args)
        scene_spec = load_scene(source, clock)
        pw, ph = panel_size(spec)
        code = CodePanel(scene_spec, clock, pw, ph, accent=palette(scene_spec.palette).ripple, name=script_name)
        print(f"scene: {script_name} ({scene_spec.template}, {scene_spec.palette})")
        silent, final = out / "clip_silent.mp4", out / "clip.mp4"
        step = max(1, clock.n_frames // 10)

        def progress(i: int, n: int) -> None:
            if i % step == 0 or i == n:
                print(f"  frame {i}/{n}", flush=True)

        print(f"rendering {clock.n_frames} frames at {spec.width}x{spec.height}, {clock.fps:g} fps")
        stats = render_clip(clock, scripted(scene_spec), silent, spec, progress=progress,
                            panel=None if args.no_panel else code.render)
        mux_audio(silent, segment_path, final)
    except ScriptError as exc:
        print(f"error in {script_name}:\n{exc}", file=sys.stderr)
        return 1
    except (DirectorError, LLMError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        print(f"see {out / 'director.json'}; or render a bundled scene with --example", file=sys.stderr)
        return 1
    except LyricsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except (AudioError, VideoError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"rendered in {stats.seconds:.1f} s ({stats.ms_per_frame:.0f} ms per frame)")
    print(f"wrote {final} and {silent}")
    return 0


def _script_source(args: argparse.Namespace) -> tuple[str, str]:
    """The scene script to render and the file name shown in the code panel."""
    from .scenes import example

    if getattr(args, "script", None):
        path = Path(args.script)
        return path.read_text(), path.name
    name = getattr(args, "example", None) or "classic"
    return example(name), f"{name}.py"


def _cmd_check(args: argparse.Namespace) -> int:
    from .clock import Clock
    from .lang.check import ScriptError
    from .lang.run import build_spec

    path = Path(args.script)
    try:
        source = path.read_text()
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    clock = Clock.load(args.timing) if args.timing else _sample_clock()
    try:
        spec = build_spec(source, clock)
    except ScriptError as exc:
        print(f"{path.name}: {len(exc.problems)} problem(s)\n{exc}", file=sys.stderr)
        return 1
    print(f"{path.name}: ok - {spec.template} ({spec.palette}), {len(spec.effects)} effects"
          + (f', "{spec.title}"' if spec.title else ""))
    for e in spec.effects:
        params = ", ".join(f"{k}={v:.2f}" if isinstance(v, float) else f"{k}={v}" for k, v in e.params.items())
        print(f"  line {e.line:>3}  {e.name}({params})")
    return 0


def _sample_clock():
    """A plain 20 s, 120 BPM clip with a drop at 8 s, for checking scripts without a song."""
    from .clock import Clock

    beats = [i * 0.5 for i in range(40)]
    return Clock.from_dict({
        "segment": {"start": 0, "end": 20, "duration": 20.0, "reason": "sample"},
        "bpm": 120.0, "beats": beats, "downbeats": beats[::4], "drop": 8.0,
        "sections": [{"label": "A", "start": 0, "end": 8, "energy": 0.4},
                     {"label": "B", "start": 8, "end": 20, "energy": 0.9}],
        "fps": 30, "energy": [0.5] * 600, "bands": {},
    })


def _cmd_examples(args: argparse.Namespace) -> int:
    from .scenes.scripted import EXAMPLES

    for path in sorted(EXAMPLES.glob("*.py")):
        first = path.read_text().strip().splitlines()[0].strip('"\' ')
        print(f"{path.stem:<16} {first}")
    return 0


def _song_info(args: argparse.Namespace, folder: Path | None = None):
    from .director.brief import SongInfo

    lyrics = ""
    if getattr(args, "lyrics", None):
        lyrics = Path(args.lyrics).read_text(encoding="utf-8", errors="replace")
    elif folder is not None and (folder / "lyrics.txt").exists():
        lyrics = (folder / "lyrics.txt").read_text(encoding="utf-8", errors="replace")
    return SongInfo(title=args.title or "", artist=args.artist or "", lyrics=lyrics, hint=args.hint or "")


def _model_name(args: argparse.Namespace) -> str:
    import os

    name = getattr(args, "model", None) or os.environ.get("VINYLVERSE_MODEL", "")
    if not name:
        raise ValueError("choose a model with --model provider:model (or set VINYLVERSE_MODEL), "
                         "e.g. --model anthropic:<model id> or --model openai:<model id>")
    return name


def run_director(folder: Path, args: argparse.Namespace) -> Path:
    """Write scene.py for the analysed song in ``folder``. Returns the script path."""
    import json

    from .director import connect
    from .director.cache import cache_key, cached_scene
    from .director.direct import DirectorError, direct
    from .director.report import write_direction, write_failure

    timing = json.loads((folder / "timing.json").read_text())
    model, info = _model_name(args), _song_info(args, folder)
    key = cache_key(timing, info, model)
    if not args.redirect and (scene := cached_scene(folder, key)):
        print(f"  reusing the scene {model} wrote for this song and these options (--redirect for a new one)")
        return scene
    llm = connect(model)
    try:
        result = direct(timing, info, llm, max_attempts=args.attempts, sandbox=not args.no_sandbox,
                        log=lambda msg: print(f"  {msg}", flush=True))
    except DirectorError as exc:
        write_failure(exc, folder)
        raise
    report = write_direction(result, folder, key=key)
    print(f"scene: \"{result.spec.title or 'untitled'}\" ({result.spec.template}, {result.spec.palette}) after "
          f"{report['attempts']} attempt(s), {report['input_tokens'] + report['output_tokens']} tokens")
    for w in result.warnings:
        print(f"  note: {w}")
    return folder / "scene.py"


def _cmd_direct(args: argparse.Namespace) -> int:
    from .director.direct import DirectorError
    from .director.llm import LLMError

    folder = Path(args.folder)
    if not (folder / "timing.json").exists():
        print(f"error: no timing.json in {folder}; run `vinylverse analyze song.mp3 -o {folder}` first", file=sys.stderr)
        return 1
    try:
        path = run_director(folder, args)
    except (DirectorError, LLMError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        if isinstance(exc, DirectorError):
            print(f"see {folder / 'director.json'} and {folder / 'scene_rejected.py'}", file=sys.stderr)
        return 1
    print(f"wrote {path}, {folder / 'plan.md'} and {folder / 'director.json'}")
    return 0


def run_lyrics(folder: Path, source: str, title: str, artist: str) -> None:
    from .lyrics.stage import attach, get_lyrics

    lyrics = get_lyrics(source, folder, title=title or "", artist=artist or "")
    timing = attach(folder, lyrics)
    if lyrics is None:
        print("lyrics: none found")
    elif lyrics.instrumental:
        print(f"lyrics: {lyrics.source} says this is instrumental")
    else:
        kind = "synced" if lyrics.synced else "plain text"
        print(f"lyrics: {lyrics.source}, {kind}, {len(timing['lyrics'])} lines sung during the clip")


def _cmd_lyrics(args: argparse.Namespace) -> int:
    from .lyrics.lrclib import LyricsError

    folder = Path(args.folder)
    if not (folder / "timing.json").exists():
        print(f"error: no timing.json in {folder}; run `vinylverse analyze song.mp3 -o {folder}` first", file=sys.stderr)
        return 1
    try:
        run_lyrics(folder, args.source, args.title, args.artist)
    except (LyricsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {folder / 'lyrics.txt'} and updated {folder / 'timing.json'}")
    return 0


def _cmd_bakeoff(args: argparse.Namespace) -> int:
    from .bakeoff.manifest import ManifestError, load_manifest
    from .bakeoff.run import reset, run_bakeoff
    from .bakeoff.score import blind, summary

    out = Path(args.out)
    try:
        if args.step == "run":
            manifest = load_manifest(args.manifest)
            for w in manifest.warnings:
                print(f"note: {w}")
            models = [m.strip() for m in args.models.split(",") if m.strip()]
            sources = [s.strip() for s in args.lyrics_sources.split(",") if s.strip()]
            if args.fresh:
                reset(out)
            run_bakeoff(manifest, models, sources, out, previews=not args.no_previews, scale=args.scale,
                        attempts=args.attempts)
            print(f"results in {out / 'models.jsonl'} and {out / 'lyrics.jsonl'}; next: vinylverse bakeoff blind")
        elif args.step == "blind":
            folder = blind(out)
            print(f"rate the clips in {folder} in {folder / 'ratings.csv'} (1-5 each); "
                  f"don't open key.json until you're done; then: vinylverse bakeoff score")
        else:
            summary(out)
            print((out / "summary.md").read_text())
    except (ManifestError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


def _cmd_trending(args: argparse.Namespace) -> int:
    import json as _json

    from .discover.charts import ChartError
    from .discover.trending import TrendingCache, charts_from_env

    charts = tuple(c.strip() for c in args.charts.split(",") if c.strip()) if args.charts else charts_from_env()
    default = Path(os.environ["VINYLVERSE_DATA"]) if os.environ.get("VINYLVERSE_DATA") else \
        Path.home() / ".cache" / "vinylverse"
    cache = TrendingCache(Path(args.cache) if args.cache else default / "trending.json", charts)
    try:
        trending = cache.get(refresh=args.refresh)
    except ChartError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(_json.dumps(trending.as_dict(args.limit), indent=1))
        return 0
    when = time.strftime("%d %b %H:%M", time.localtime(trending.updated))
    print(f"Trending on {', '.join(trending.charts)} (updated {when}{', old list: charts unreachable' if trending.stale else ''})")
    for chart, why in trending.errors.items():
        print(f"  ({chart} couldn't be read: {why})")
    for i, song in enumerate(trending.songs[:args.limit], 1):
        ranks = ", ".join(f"#{r} {c}" for c, r in song.charts.items())
        print(f"{i:3}. {song.title} - {song.artist}   [{ranks}]")
    print("Upload a song you own and use --segment hook to start the clip on its chorus.")
    return 0


def _app_missing() -> int:
    print('the web app needs its extra: pip install -e ".[app]"', file=sys.stderr)
    return 2


def _cmd_serve(args: argparse.Namespace) -> int:
    try:
        import uvicorn

        from .app.api import Settings, create_app
        from .app.queue import make_queue
        from .app.store import JobStore
    except ImportError:
        return _app_missing()
    settings = Settings(data_dir=Path(args.data))
    queue = make_queue(JobStore(settings.data_dir), kind=args.queue, url=args.redis_url)
    print(f"VinylVerse API on http://{args.host}:{args.port} (docs at /docs), {queue.kind} queue, data in {args.data}")
    uvicorn.run(create_app(settings, queue), host=args.host, port=args.port, log_level="info")
    return 0


def _cmd_worker(args: argparse.Namespace) -> int:
    try:
        from .app.queue import run_worker
    except ImportError:
        return _app_missing()
    run_worker(args.data, url=args.redis_url, burst=args.burst)
    return 0


def _cmd_ui(args: argparse.Namespace) -> int:
    try:
        import streamlit  # noqa: F401
    except ImportError:
        return _app_missing()
    import subprocess

    ui = Path(__file__).parent / "app" / "ui.py"
    env = {**os.environ, "VINYLVERSE_API_URL": args.api}
    cmd = [sys.executable, "-m", "streamlit", "run", str(ui), "--server.address", args.host,
           "--server.port", str(args.port), "--browser.gatherUsageStats", "false"]
    return subprocess.call(cmd, env=env)


def _add_director_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--model", help="director model as provider:model (default: $VINYLVERSE_MODEL)")
    p.add_argument("--title", help="song title, for the director and --segment hook")
    p.add_argument("--artist", help="artist, for the director and --segment hook")
    p.add_argument("--lyrics", help="text file with the lyrics (sent to the model, never shown in the clip)")
    p.add_argument("--hint", help='style wish, e.g. "cozy winter night" or "neon"')
    p.add_argument("--attempts", type=int, default=4, help="first try plus retries (default 4)")
    p.add_argument("--no-sandbox", action="store_true", help="skip the test render of each draft")
    p.add_argument("--redirect", action="store_true",
                   help="ask for a new scene even if one was already written for the same song and options")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vinylverse", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    still = sub.add_parser("still", help="render one frame of the turntable room to an image")
    still.add_argument("-o", "--out", default="out/still.png", help="output image path (default: out/still.png)")
    still.add_argument("--spin", type=float, default=0.0, help="record rotation in radians")
    still.add_argument("--scale", type=float, default=1.0, help="frame scale, e.g. 0.5 for a quick preview")
    still.add_argument("--no-glow", action="store_true", help="skip the bloom pass")
    still.add_argument("--scene-only", action="store_true", help="crop to the scene, without the code-panel area")
    still.set_defaults(func=_cmd_still)

    analyze = sub.add_parser("analyze", help="analyse a song and write timing.json for its best segment")
    analyze.add_argument("audio", help="audio file (MP3, WAV, M4A, FLAC, OGG), up to 10 minutes")
    analyze.add_argument("-o", "--out", default="out", help="output folder (default: out)")
    analyze.add_argument("--start", type=float, help="segment start in seconds (snapped to a bar line)")
    analyze.add_argument("--end", type=float, help="segment end in seconds (snapped to a bar line)")
    analyze.add_argument("--tempo-scale", type=float, default=1, choices=[0.5, 1, 2],
                         help="fix a half- or double-time tempo: 2 doubles the beats, 0.5 halves them")
    _add_segment_options(analyze)
    analyze.add_argument("--title", default="", help="song title, for --segment hook")
    analyze.add_argument("--artist", default="", help="song artist, for --segment hook")
    analyze.set_defaults(func=_cmd_analyze)

    clip = sub.add_parser("clip", help="turn a song into a beat-reactive vinyl clip (MP4)")
    clip.add_argument("audio", help="audio file (MP3, WAV, M4A, FLAC, OGG), up to 10 minutes")
    clip.add_argument("-o", "--out", default="out", help="output folder (default: out)")
    clip.add_argument("--start", type=float, help="segment start in seconds (snapped to a bar line)")
    clip.add_argument("--end", type=float, help="segment end in seconds (snapped to a bar line)")
    clip.add_argument("--tempo-scale", type=float, default=1, choices=[0.5, 1, 2],
                      help="fix a half- or double-time tempo: 2 doubles the beats, 0.5 halves them")
    _add_segment_options(clip)
    clip.add_argument("--scale", type=float, default=1.0, help="frame scale, e.g. 0.5 for a quick preview")
    clip.add_argument("--reuse", action="store_true",
                      help="reuse timing.json and segment.wav already in the output folder")
    clip.add_argument("--no-panel", action="store_true", help="leave the area under the scene empty")
    which = clip.add_mutually_exclusive_group()
    which.add_argument("--example", help="bundled scene script to use (see `vinylverse examples`; default classic)")
    which.add_argument("--script", help="your own scene script file")
    which.add_argument("--director", action="store_true",
                       help="have an LLM write the scene (see the director options below)")
    _add_director_options(clip)
    clip.add_argument("--lyrics-source", help="find lyrics first: auto, lrclib, whisper[:size] or file:PATH")
    clip.set_defaults(func=_cmd_clip)

    check = sub.add_parser("check", help="check a scene script and show what it does")
    check.add_argument("script", help="scene script file")
    check.add_argument("--timing", help="timing.json to resolve times against (default: a sample 20 s clip)")
    check.set_defaults(func=_cmd_check)

    direct_cmd = sub.add_parser("direct", help="have an LLM write the scene for an analysed song")
    direct_cmd.add_argument("folder", help="folder with timing.json (from analyze or clip)")
    _add_director_options(direct_cmd)
    direct_cmd.set_defaults(func=_cmd_direct)

    lyrics_cmd = sub.add_parser("lyrics", help="find the lyrics for an analysed song, for the director")
    lyrics_cmd.add_argument("folder", help="folder with timing.json and segment.wav (from analyze or clip)")
    lyrics_cmd.add_argument("--source", default="auto",
                            help="auto, lrclib, whisper[:size] or file:PATH (default auto)")
    lyrics_cmd.add_argument("--title", help="song title (LRCLIB needs it)")
    lyrics_cmd.add_argument("--artist", help="artist (LRCLIB needs it)")
    lyrics_cmd.set_defaults(func=_cmd_lyrics)

    bake = sub.add_parser("bakeoff", help="compare director models and lyrics sources on a set of songs")
    steps = bake.add_subparsers(dest="step", required=True)
    run = steps.add_parser("run", help="run every song through every lyrics source and model")
    run.add_argument("manifest", help="JSON list of songs (see docs/bakeoff-songs.example.json)")
    run.add_argument("--models", required=True, help="comma-separated provider:model list")
    run.add_argument("--lyrics-sources", default="lrclib,whisper:small",
                     help="comma-separated lyrics sources to compare (default lrclib,whisper:small)")
    run.add_argument("--no-previews", action="store_true", help="skip rendering preview clips")
    run.add_argument("--scale", type=float, default=0.35, help="preview size (default 0.35)")
    run.add_argument("--attempts", type=int, default=4, help="director attempts per song (default 4)")
    run.add_argument("--fresh", action="store_true", help="forget earlier results (keeps the song analyses)")
    for step in (run, steps.add_parser("blind", help="make an anonymous set of previews to rate"),
                 steps.add_parser("score", help="combine results and ratings into summary.md")):
        step.add_argument("-o", "--out", default="bakeoff", help="bake-off folder (default bakeoff)")
    bake.set_defaults(func=_cmd_bakeoff)

    examples = sub.add_parser("examples", help="list the bundled scene scripts")
    examples.set_defaults(func=_cmd_examples)

    trend = sub.add_parser("trending", help="list songs trending now on live charts")
    trend.add_argument("--charts", help="charts to merge, e.g. apple:in,deezer:0 (default VINYLVERSE_CHARTS or "
                                        "apple:us,deezer:0)")
    trend.add_argument("-n", "--limit", type=int, default=20, help="how many songs to show (default 20)")
    trend.add_argument("--refresh", action="store_true", help="ask the charts again even if the list is fresh")
    trend.add_argument("--json", action="store_true", help="print the list as JSON")
    trend.add_argument("--cache", help="where to keep the list (default VINYLVERSE_DATA or ~/.cache/vinylverse)")
    trend.set_defaults(func=_cmd_trending)

    serve = sub.add_parser("serve", help="run the web API (needs the app extra)")
    serve.add_argument("--host", default="127.0.0.1", help="address to listen on (default 127.0.0.1, this machine only)")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--queue", choices=("local", "redis"), default=None,
                       help="where jobs wait (default: redis if VINYLVERSE_REDIS_URL is set, else local)")
    worker = sub.add_parser("worker", help="process jobs from the Redis queue (needs the app extra)")
    worker.add_argument("--burst", action="store_true", help="stop once the queue is empty")
    for p in (serve, worker):
        p.add_argument("--data", default=os.environ.get("VINYLVERSE_DATA", "data"),
                       help="folder for jobs and the job database (default ./data or VINYLVERSE_DATA)")
        p.add_argument("--redis-url", default=None, help="Redis URL (default VINYLVERSE_REDIS_URL)")
    serve.set_defaults(func=_cmd_serve)
    ui_cmd = sub.add_parser("ui", help="run the web UI (needs the app extra and a running API)")
    ui_cmd.add_argument("--api", default=os.environ.get("VINYLVERSE_API_URL", "http://127.0.0.1:8000"),
                        help="the API's address (default VINYLVERSE_API_URL or http://127.0.0.1:8000)")
    ui_cmd.add_argument("--host", default="127.0.0.1")
    ui_cmd.add_argument("--port", type=int, default=8501)
    ui_cmd.set_defaults(func=_cmd_ui)
    worker.set_defaults(func=_cmd_worker)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
