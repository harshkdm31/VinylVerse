"""The bake-off test set: a JSON file listing your songs.

Songs stay on your machine (keep them in the repo's ignored audio/ folder);
only the manifest's shape is in the repo. Paths are relative to the
manifest file. Ten songs covering different tempos and moods is the plan.

{
  "name": "first-ten",
  "songs": [
    {"id": "song01", "audio": "song01.mp3", "title": "Title", "artist": "Artist",
     "lyrics_reference": "song01.lrc", "hint": "", "tempo_scale": 1, "notes": "slow, acoustic"}
  ]
}

lyrics_reference is a lyrics file you have checked by hand (LRC with times,
or plain text), used to score the lyrics sources. Everything except id and
audio is optional.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

RECOMMENDED_SONGS = 10


class ManifestError(ValueError):
    pass


@dataclass
class Song:
    id: str
    audio: Path
    title: str = ""
    artist: str = ""
    lyrics_reference: Path | None = None
    hint: str = ""
    start: float | None = None
    end: float | None = None
    tempo_scale: float = 1
    notes: str = ""


@dataclass
class Manifest:
    name: str
    songs: list[Song]
    path: Path
    warnings: list[str]


def load_manifest(path: str | Path) -> Manifest:
    path = Path(path)
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise ManifestError(f"can't read {path}: {exc}") from None
    base = path.resolve().parent
    entries = data.get("songs")
    if not isinstance(entries, list) or not entries:
        raise ManifestError("the manifest needs a non-empty \"songs\" list")

    problems, songs, seen = [], [], set()
    for i, e in enumerate(entries, 1):
        where = f"song {i}"
        if not isinstance(e, dict):
            problems.append(f"{where}: must be an object")
            continue
        sid = str(e.get("id", ""))
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", sid):
            problems.append(f"{where}: id must be 1-40 letters, digits, - or _")
        elif sid in seen:
            problems.append(f"{where}: id '{sid}' is used twice")
        seen.add(sid)
        audio = base / str(e.get("audio", ""))
        if not e.get("audio") or not audio.is_file():
            problems.append(f"{where} ({sid}): audio file {audio} not found")
        ref = e.get("lyrics_reference")
        ref_path = base / ref if ref else None
        if ref_path is not None and not ref_path.is_file():
            problems.append(f"{where} ({sid}): lyrics_reference {ref_path} not found")
        if e.get("tempo_scale", 1) not in (0.5, 1, 2):
            problems.append(f"{where} ({sid}): tempo_scale must be 0.5, 1 or 2")
        songs.append(Song(sid, audio, str(e.get("title", "")), str(e.get("artist", "")), ref_path,
                          str(e.get("hint", "")), e.get("start"), e.get("end"), e.get("tempo_scale", 1),
                          str(e.get("notes", ""))))
    if problems:
        raise ManifestError("\n".join(problems))

    warnings = []
    if len(songs) != RECOMMENDED_SONGS:
        warnings.append(f"{len(songs)} songs; the plan is {RECOMMENDED_SONGS} covering different tempos and moods")
    missing = [s.id for s in songs if not (s.title and s.artist)]
    if missing:
        warnings.append(f"no title/artist for {', '.join(missing)}: LRCLIB can't be tried for them")
    if not any(s.lyrics_reference for s in songs):
        warnings.append("no lyrics_reference files: lyrics sources can't be scored")
    return Manifest(str(data.get("name", path.stem)), songs, path, warnings)
