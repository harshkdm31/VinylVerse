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
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
