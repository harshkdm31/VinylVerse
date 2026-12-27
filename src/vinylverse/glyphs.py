"""Glyph atlas: pre-rendered character tiles sorted by how much ink they carry.

Every frame is drawn as a grid of characters. A cell's brightness picks a
glyph with matching ink coverage, so darker areas use sparse glyphs (``.`` ``'``)
and brighter areas use dense ones (``M`` ``@``). Several glyphs share each
brightness band, and the choice inside a band is a fixed hash of the cell's
position, which gives surfaces the stitched, text-like texture of the look.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cairocffi as cairo
import numpy as np

DEFAULT_CHARSET = (
    " .'`,:;-~_^\"=+*<>!?/\\|()[]{}ilrtfjcvxzsunoeawkhbdpqgy"
    "IFLJTCYXZUNOAEWKHBDPQGRSVM0123456789#%&$@"
)
DEFAULT_FONT = "DejaVu Sans Mono"


@dataclass
class GlyphAtlas:
    """Character tiles for one cell size.

    Attributes:
        cell_w, cell_h: cell size in pixels.
        chars: the characters, sorted from least to most ink.
        tiles: uint8 array (n_glyphs, cell_h, cell_w), 0 = no ink, 255 = full ink.
        coverage: float array (n_glyphs,), ink coverage normalised to 0..1.
        levels: number of brightness bands.
        table: int array (levels, band_width) of glyph indices per band.
    """

    cell_w: int
    cell_h: int
    chars: str
    tiles: np.ndarray
    coverage: np.ndarray
    levels: int
    table: np.ndarray = field(repr=False)

    @classmethod
    def build(
        cls,
        cell_w: int = 6,
        cell_h: int = 10,
        charset: str = DEFAULT_CHARSET,
        font: str = DEFAULT_FONT,
        font_size: float | None = None,
        levels: int = 24,
        bold: bool = True,
    ) -> "GlyphAtlas":
        """Render ``charset`` into tiles and group the glyphs into brightness bands."""
        if cell_w < 2 or cell_h < 2:
            raise ValueError("cell size must be at least 2x2 pixels")
        chars = "".join(dict.fromkeys(charset))  # drop duplicates, keep order
        if " " not in chars:
            chars = " " + chars
        size = font_size if font_size is not None else cell_h * 0.95

        tiles = np.stack([_render_glyph(c, cell_w, cell_h, font, size, bold) for c in chars])
        raw = tiles.reshape(len(chars), -1).mean(axis=1) / 255.0

        order = np.argsort(raw, kind="stable")
        tiles = tiles[order]
        chars = "".join(chars[i] for i in order)
        raw = raw[order]
        span = raw[-1] - raw[0]
        coverage = (raw - raw[0]) / span if span > 0 else np.zeros_like(raw)

        table = _band_table(coverage, levels)
        return cls(cell_w, cell_h, chars, tiles, coverage, levels, table)

    def indices(self, lum: np.ndarray) -> np.ndarray:
        """Map a (rows, cols) brightness field in 0..1 to glyph indices.

        The same field always gives the same glyphs (no randomness), so renders
        are deterministic.
        """
        lum = np.clip(np.asarray(lum, dtype=np.float32), 0.0, 1.0)
        level = np.minimum((lum * self.levels).astype(np.int32), self.levels - 1)
        rows, cols = lum.shape
        y, x = np.mgrid[0:rows, 0:cols].astype(np.uint32)
        h = (x * np.uint32(73856093)) ^ (y * np.uint32(19349663))
        h ^= h >> np.uint32(13)
        pick = (h % np.uint32(self.table.shape[1])).astype(np.int32)
        return self.table[level, pick]


def _render_glyph(char: str, w: int, h: int, font: str, size: float, bold: bool) -> np.ndarray:
    """Draw one character white-on-black, centred in a w x h tile."""
    surface = cairo.ImageSurface(cairo.FORMAT_A8, w, h)
    ctx = cairo.Context(surface)
    weight = cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL
    ctx.select_font_face(font, cairo.FONT_SLANT_NORMAL, weight)
    ctx.set_font_size(size)
    opts = cairo.FontOptions()
    opts.set_antialias(cairo.ANTIALIAS_GRAY)
    opts.set_hint_style(cairo.HINT_STYLE_NONE)
    ctx.set_font_options(opts)
    if char.strip():
        ext = ctx.text_extents(char)
        x = (w - ext[4]) / 2.0  # centre on advance width
        ascent, descent = ctx.font_extents()[:2]
        y = (h + ascent - descent) / 2.0
        ctx.move_to(x, y)
        ctx.show_text(char)
    surface.flush()
    stride = surface.get_stride()
    buf = np.frombuffer(surface.get_data(), dtype=np.uint8).reshape(h, stride)
    return buf[:, :w].copy()


def _band_table(coverage: np.ndarray, levels: int) -> np.ndarray:
    """Group glyphs into ``levels`` brightness bands of equal width.

    A band with no glyph of its own borrows the nearest glyph by coverage.
    Each row is padded by cycling its members so every band has the same width.
    """
    members: list[list[int]] = []
    for b in range(levels):
        lo, hi = b / levels, (b + 1) / levels
        idx = [i for i, c in enumerate(coverage) if lo <= c < hi or (b == levels - 1 and c == hi)]
        if not idx:
            mid = (lo + hi) / 2.0
            idx = [int(np.argmin(np.abs(coverage - mid)))]
        members.append(idx)
    width = max(len(m) for m in members)
    table = np.array([[m[i % len(m)] for i in range(width)] for m in members], dtype=np.int32)
    # Band 0 is always blank so empty space stays empty.
    table[0, :] = 0
    return table
