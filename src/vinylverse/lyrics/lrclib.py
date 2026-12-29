"""Synced lyrics from LRCLIB (https://lrclib.net), a free, open lyrics database.

No key is needed. Requests identify VinylVerse in the User-Agent, as LRCLIB
asks, are sent one at a time, and honour Retry-After on 429. An exact match
(title, artist and length within 2 s) is tried first, then a search.
LRCLIB_BASE_URL can point elsewhere, for tests.
"""

from __future__ import annotations

import json
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from .. import __version__
from .lines import LyricLine, parse_lrc

USER_AGENT = f"VinylVerse/{__version__} (https://github.com/harshkdm31/VinylVerse)"
TIMEOUT = 20.0
sleep = time.sleep  # replaced in tests


class LyricsError(RuntimeError):
    pass


@dataclass
class Lyrics:
    source: str
    lines: list[LyricLine] = field(default_factory=list)  # timed, in song time; empty if only plain text
    plain: str = ""
    instrumental: bool = False

    @property
    def synced(self) -> bool:
        return bool(self.lines)

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines) if self.lines else self.plain


def fetch(title: str, artist: str, duration: float | None = None, album: str | None = None) -> Lyrics | None:
    """Lyrics for a song, or None if LRCLIB doesn't have them."""
    if not title or not artist:
        raise LyricsError("LRCLIB needs both a title and an artist")
    params = {"track_name": title, "artist_name": artist}
    if album:
        params["album_name"] = album
    if duration:
        params["duration"] = str(int(round(duration)))
    record = _get("/api/get", params)
    if record is None:
        results = _get("/api/search", {k: v for k, v in params.items() if k != "duration"}) or []
        record = _best(results, duration)
    if record is None:
        return None
    if record.get("instrumental"):
        return Lyrics("lrclib", instrumental=True)
    synced = record.get("syncedLyrics") or ""
    plain = record.get("plainLyrics") or ""
    if synced:
        return Lyrics("lrclib", parse_lrc(synced, song_end=record.get("duration")), plain)
    return Lyrics("lrclib", plain=plain) if plain else None


def _best(results: list[dict], duration: float | None) -> dict | None:
    """Prefer synced lyrics, then the closest length (within 5 s if a length is known)."""
    usable = [r for r in results if r.get("syncedLyrics") or r.get("plainLyrics") or r.get("instrumental")]
    if duration:
        usable = [r for r in usable if abs((r.get("duration") or 0) - duration) <= 5]
    if not usable:
        return None
    return min(usable, key=lambda r: (not r.get("syncedLyrics"), abs((r.get("duration") or 0) - (duration or 0))))


def _get(path: str, params: dict, retries: int = 3):
    base = (os.environ.get("LRCLIB_BASE_URL") or "https://lrclib.net").rstrip("/")
    url = f"{base}{path}?{urllib.parse.urlencode(params)}"
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, headers={"user-agent": USER_AGENT, "accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if exc.code == 429 or exc.code >= 500:
                if attempt == retries:
                    raise LyricsError(f"LRCLIB answered {exc.code} after {retries + 1} tries") from None
                wait = float(exc.headers.get("retry-after") or 2 ** attempt) if exc.headers else 2 ** attempt
                sleep(min(60.0, wait) * (1 + 0.3 * random.random()))  # jitter, as LRCLIB asks
                continue
            raise LyricsError(f"LRCLIB answered {exc.code}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            if attempt == retries:
                raise LyricsError(f"could not reach LRCLIB: {getattr(exc, 'reason', exc)}") from None
            sleep(2 ** attempt)
        except json.JSONDecodeError:
            raise LyricsError("LRCLIB sent a reply that isn't JSON") from None
    return None  # pragma: no cover
