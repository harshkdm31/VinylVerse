"""The lyrics stage: get lyrics for an analysed song and file them with its timing.

Sources:
  lrclib          synced lyrics from LRCLIB (needs title and artist)
  whisper[:size]  transcribe the clip's audio (needs the lyrics extra)
  file:PATH       your own lyrics file, LRC or plain text
  auto            LRCLIB if title and artist are known, else Whisper if installed

Writes lyrics.txt (the words, for the director) and fills timing.json's
"lyrics" with the lines sung during the clip, in clip time.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import lrclib
from .lines import LyricLine, for_segment, looks_like_lrc, parse_lrc
from .lrclib import Lyrics, LyricsError


def get_lyrics(source: str, folder: Path, title: str = "", artist: str = "") -> Lyrics | None:
    folder = Path(folder)
    timing = json.loads((folder / "timing.json").read_text())
    seg = timing["segment"]
    if source == "auto":
        if title and artist:
            found = lrclib.fetch(title, artist)
            if found and (found.synced or found.plain or found.instrumental):
                return found
        try:
            return _whisper(folder, seg["start"], "small")
        except LyricsError:
            return None
    if source == "lrclib":
        return lrclib.fetch(title, artist)
    if source.startswith("whisper"):
        size = source.split(":", 1)[1] if ":" in source else "small"
        return _whisper(folder, seg["start"], size)
    if source.startswith("file:"):
        path = Path(source[5:])
        text = path.read_text(encoding="utf-8", errors="replace")
        if looks_like_lrc(text):
            return Lyrics(f"file:{path.name}", parse_lrc(text))
        return Lyrics(f"file:{path.name}", plain=text.strip())
    raise LyricsError(f"unknown lyrics source '{source}'; use auto, lrclib, whisper[:size] or file:PATH")


def _whisper(folder: Path, segment_start: float, size: str) -> Lyrics:
    from .whisper import transcribe

    heard = transcribe(str(folder / "segment.wav"), model_size=size)
    # The clip's audio starts at the segment start: move lines into song time like other sources.
    heard.lines = [LyricLine(l.start + segment_start, l.end + segment_start, l.text) for l in heard.lines]
    return heard


def attach(folder: Path, lyrics: Lyrics | None) -> dict:
    """Write lyrics.txt and the clip's lines into timing.json. Returns the updated timing."""
    folder = Path(folder)
    path = folder / "timing.json"
    timing = json.loads(path.read_text())
    seg = timing["segment"]
    if lyrics is None or lyrics.instrumental:
        timing["lyrics"], timing["lyrics_source"] = [], (lyrics.source if lyrics else "none")
        (folder / "lyrics.txt").write_text("")
    else:
        lines = for_segment(lyrics.lines, seg["start"], seg["end"]) if lyrics.synced else []
        timing["lyrics"] = [l.as_dict() for l in lines]
        timing["lyrics_source"] = lyrics.source
        (folder / "lyrics.txt").write_text(lyrics.text.strip() + "\n")
    path.write_text(json.dumps(timing, indent=1))
    return timing
