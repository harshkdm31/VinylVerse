"""Command-line entry point: ``vinylverse <command>``."""

from __future__ import annotations

import argparse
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


def _cmd_analyze(args: argparse.Namespace) -> int:
    import soundfile as sf

    from .audio.ingest import AudioError
    from .audio.timing import analyse, write_timing

    start = time.perf_counter()
    try:
        timing, segment_audio = analyse(args.audio, start=args.start, end=args.end, tempo_scale=args.tempo_scale)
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
    analyze.set_defaults(func=_cmd_analyze)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
