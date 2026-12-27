"""Field-to-glyph compositor.

A scene is described as two fields sampled at the centre of every character
cell: ``lum`` (brightness, 0..1) and ``color`` (RGB, 0..1). The compositor
turns them into pixels: brightness picks each cell's glyph from the atlas,
colour tints it, and the tiles are stitched into an image.

All heavy work is whole-array numpy and OpenCV on uint8 images, so a full
1080x1920 frame takes a few tens of milliseconds.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .glyphs import GlyphAtlas


@dataclass(frozen=True)
class FrameSpec:
    """Output frame layout: a 9:16 frame with the scene in the top part.

    The bottom part is reserved for the code panel (added in a later PR).
    """

    width: int = 1080
    height: int = 1920
    scene_height: int = 1280
    cell_w: int = 5
    cell_h: int = 8
    background: tuple[int, int, int] = (7, 7, 12)
    gamma: float = 0.8
    underlay: float = 0.22

    @property
    def cols(self) -> int:
        return self.width // self.cell_w

    @property
    def rows(self) -> int:
        return self.scene_height // self.cell_h

    def scaled(self, factor: float) -> "FrameSpec":
        """A smaller (or larger) frame with the same layout and cell size, for previews and tests.

        Width and height stay even, which H.264 video needs.
        """
        cols = int(round(self.width * factor / self.cell_w))
        if (cols * self.cell_w) % 2:
            cols -= 1
        height = int(round(self.height * factor))
        return FrameSpec(
            width=cols * self.cell_w,
            height=height - height % 2,
            scene_height=int(round(self.scene_height * factor / self.cell_h)) * self.cell_h,
            cell_w=self.cell_w,
            cell_h=self.cell_h,
            background=self.background,
            gamma=self.gamma,
            underlay=self.underlay,
        )


class Grid:
    """Cell-centre coordinates of the scene area.

    ``x`` and ``y`` are in pixels of the full-size frame; ``u`` and ``v`` are
    resolution-independent (``u`` from -0.5 to 0.5 across the width, ``v``
    scaled by the same unit, 0 at the scene's vertical centre, positive down).
    Scenes are written in ``u``/``v`` so they look the same at any size.
    """

    def __init__(self, spec: FrameSpec):
        self.spec = spec
        rows, cols = spec.rows, spec.cols
        j, i = np.mgrid[0:rows, 0:cols].astype(np.float32)
        self.x = (i + 0.5) * spec.cell_w
        self.y = (j + 0.5) * spec.cell_h
        unit = float(spec.cols * spec.cell_w)
        self.u = (self.x - unit / 2.0) / unit
        self.v = (self.y - rows * spec.cell_h / 2.0) / unit
        self.shape = (rows, cols)
        # Size of one cell in u/v units, for anti-aliasing edges.
        self.px = spec.cell_w / unit


class Canvas:
    """Back-to-front painter for brightness and colour fields."""

    def __init__(self, grid: Grid):
        self.grid = grid
        self.lum = np.zeros(grid.shape, dtype=np.float32)
        self.color = np.zeros(grid.shape + (3,), dtype=np.float32)

    def paint(self, mask, lum, color) -> None:
        """Lay a layer over what is there. ``mask`` (0..1) is the layer's opacity per cell.

        ``lum`` may be a scalar or a field; ``color`` an RGB triple or a (rows, cols, 3) field.
        """
        m = np.clip(np.asarray(mask, dtype=np.float32), 0.0, 1.0)
        m = np.broadcast_to(m, self.grid.shape)
        lum = np.broadcast_to(np.asarray(lum, dtype=np.float32), self.grid.shape)
        color = np.asarray(color, dtype=np.float32)
        if color.ndim == 1:
            color = np.broadcast_to(color, self.grid.shape + (3,))
        self.lum += (lum - self.lum) * m
        self.color += (color - self.color) * m[..., None]

    def add_light(self, amount, color) -> None:
        """Brighten additively (lamp light, glints). ``amount`` is a 0..1 field."""
        a = np.clip(np.asarray(amount, dtype=np.float32), 0.0, 1.0)
        a = np.broadcast_to(a, self.grid.shape)
        self.lum = np.clip(self.lum + a, 0.0, 1.0)
        color = np.asarray(color, dtype=np.float32)
        self.color += (color - self.color) * (a[..., None] * 0.6)


def compose(atlas: GlyphAtlas, lum: np.ndarray, color: np.ndarray, spec: FrameSpec) -> np.ndarray:
    """Turn cell fields into an RGB uint8 image of the scene area."""
    if (atlas.cell_w, atlas.cell_h) != (spec.cell_w, spec.cell_h):
        raise ValueError("atlas cell size does not match the frame spec")
    rows, cols = lum.shape
    h, w = spec.cell_h, spec.cell_w

    lum = np.clip(lum, 0.0, 1.0)
    # A gamma under 1 lifts mid-tones into denser glyphs, so shapes read clearly.
    idx = atlas.indices(lum ** spec.gamma)
    mask = atlas.tiles[idx].transpose(0, 2, 1, 3).reshape(rows * h, cols * w)

    # Bright cells are drawn in fuller colour; dim cells keep their hue but fade.
    gain = 0.5 + 0.5 * lum
    cell_rgb = np.clip(color * gain[..., None] * 255.0, 0, 255).astype(np.uint8)
    rgb = cv2.resize(cell_rgb, (cols * w, rows * h), interpolation=cv2.INTER_NEAREST)

    ink = cv2.multiply(rgb, cv2.merge([mask, mask, mask]), scale=1.0 / 255.0)

    # Underpaint: a dim, smoothed copy of the colours behind the glyphs, so
    # shapes still read in the gaps between characters.
    bg_cells = np.empty((rows, cols, 3), dtype=np.float32)
    bg_cells[:] = np.asarray(spec.background, dtype=np.float32)
    bg_cells += color * (lum[..., None] * spec.underlay * 255.0)
    bg_cells = np.clip(bg_cells, 0, 255).astype(np.uint8)
    bg = cv2.resize(bg_cells, (cols * w, rows * h), interpolation=cv2.INTER_LINEAR)
    return cv2.add(bg, ink)


def glow(scene_rgb: np.ndarray, lum: np.ndarray, color: np.ndarray, spec: FrameSpec,
         strength: float = 0.85, threshold: float = 0.8, radius_px: float = 44.0) -> np.ndarray:
    """Add bloom around the brightest cells (lamp, label, LEDs).

    The glow is built from the cell fields, blurred at quarter size (cheap even
    for wide radii) and added on top of the glyph image.
    """
    rows, cols = lum.shape
    amount = np.clip((lum - threshold) / (1.0 - threshold), 0.0, 1.0) ** 2
    src = np.clip(color * amount[..., None] * 255.0 * strength, 0, 255).astype(np.uint8)
    qw, qh = max(1, cols * spec.cell_w // 4), max(1, rows * spec.cell_h // 4)
    small = cv2.resize(src, (qw, qh), interpolation=cv2.INTER_LINEAR)
    sigma = radius_px / 4.0
    small = cv2.GaussianBlur(small, (0, 0), sigmaX=sigma, sigmaY=sigma)
    halo = cv2.resize(small, (scene_rgb.shape[1], scene_rgb.shape[0]), interpolation=cv2.INTER_LINEAR)
    return cv2.add(scene_rgb, halo)


def render_frame(lum: np.ndarray, color: np.ndarray, atlas: GlyphAtlas, spec: FrameSpec,
                 bloom: bool = True, panel: np.ndarray | None = None) -> np.ndarray:
    """Fields in, full RGB frame out: glyphs, then glow, then the frame layout.

    ``panel`` is an optional RGB image for the area under the scene (the code panel).
    """
    scene = compose(atlas, lum, color, spec)
    if bloom:
        scene = glow(scene, lum, color, spec)
    return assemble_frame(scene, spec, panel)


_BLANK: dict[FrameSpec, np.ndarray] = {}


def panel_size(spec: FrameSpec) -> tuple[int, int]:
    """(width, height) of the area under the scene."""
    return spec.width, spec.height - spec.scene_height


def assemble_frame(scene_rgb: np.ndarray, spec: FrameSpec, panel: np.ndarray | None = None) -> np.ndarray:
    """Place the scene at the top of a full frame and the panel (if any) under it."""
    if spec not in _BLANK:
        blank = np.empty((spec.height, spec.width, 3), dtype=np.uint8)
        blank[:] = spec.background
        _BLANK.clear()
        _BLANK[spec] = blank
    frame = _BLANK[spec].copy()
    h, w = scene_rgb.shape[:2]
    frame[:h, :w] = scene_rgb
    if panel is not None:
        pw, ph = panel_size(spec)
        if panel.shape != (ph, pw, 3):
            raise ValueError(f"panel must be {pw}x{ph}, got {panel.shape[1]}x{panel.shape[0]}")
        frame[spec.scene_height:] = panel
    return frame
