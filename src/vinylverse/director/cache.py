"""Reuse a director's scene when nothing that shaped it has changed.

The key covers the timing sheet, everything the user told the director,
the model and the full system prompt, so a new song, a new hint, a new
model or a changed prompt (for example after a catalog change) all bring
a fresh scene.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from .brief import SongInfo
from .prompt import system_prompt


def cache_key(timing: dict, info: SongInfo, model: str) -> str:
    blob = json.dumps({"timing": timing, "info": asdict(info), "model": model, "prompt": system_prompt()},
                      sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def cached_scene(folder: str | Path, key: str) -> Path | None:
    """scene.py in ``folder`` if the last successful direction there has this key."""
    folder = Path(folder)
    try:
        report = json.loads((folder / "director.json").read_text())
    except (OSError, json.JSONDecodeError):
        return None
    scene = folder / "scene.py"
    if report.get("ok") and report.get("key") == key and scene.exists():
        return scene
    return None
