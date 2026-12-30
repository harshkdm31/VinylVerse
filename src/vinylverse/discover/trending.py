"""One trending list from several charts, cached so the charts aren't asked on every request.

A song's score adds up its standing on each chart (1/rank-style, so the top
of any chart counts most) and gets a bonus for appearing on more than one.
Titles are compared without "(feat. ...)", "- Remastered" and the like, so
the same song from two charts becomes one entry.
"""

from __future__ import annotations

import json
import os
import re
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .charts import ChartError, ChartSong, fetch_chart

DEFAULT_CHARTS = ("apple:us", "deezer:0")


def charts_from_env() -> tuple[str, ...]:
    """VINYLVERSE_CHARTS, e.g. "apple:in,deezer:0", or the defaults."""
    raw = os.environ.get("VINYLVERSE_CHARTS", "")
    return tuple(c.strip() for c in raw.split(",") if c.strip()) or DEFAULT_CHARTS
TTL = 6 * 3600  # charts change daily; a few hours is fresh enough
_EXTRA = re.compile(r"\s*([(\[](feat|ft|with|prod)\.?\s[^)\]]*[)\]]|-\s*(remaster|radio edit|single version|"
                    r"original mix|from\s).*)$", re.I)
_FEAT = re.compile(r"\s*[,&]\s*.*$|\s+(feat\.?|ft\.?|featuring|x|and|with)\s+.*$", re.I)  # keep the lead artist


@dataclass
class TrendingSong:
    title: str
    artist: str
    score: float
    charts: dict[str, int] = field(default_factory=dict)  # chart -> rank
    url: str = ""
    artwork: str = ""
    duration: float | None = None

    def as_dict(self) -> dict:
        return {"title": self.title, "artist": self.artist, "score": round(self.score, 4), "charts": self.charts,
                "url": self.url, "artwork": self.artwork, "duration": self.duration}


def song_key(title: str, artist: str) -> str:
    """How two chart entries are recognised as the same song."""
    def norm(s: str) -> str:
        s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
        return re.sub(r"[^a-z0-9]+", " ", s).strip()

    t = title
    while True:
        cut = _EXTRA.sub("", t)
        if cut == t:
            break
        t = cut
    return f"{norm(t)}|{norm(_FEAT.sub('', artist))}"


def merge(charts: dict[str, list[ChartSong]]) -> list[TrendingSong]:
    songs: dict[str, TrendingSong] = {}
    for name, entries in charts.items():
        size = max(len(entries), 1)
        for entry in entries:
            key = song_key(entry.title, entry.artist)
            song = songs.get(key)
            if song is None:
                song = songs[key] = TrendingSong(entry.title, entry.artist, 0.0)
            song.charts[name] = min(entry.rank, song.charts.get(name, entry.rank))
            song.score += 1.0 - (entry.rank - 1) / size  # 1 at the top, near 0 at the bottom
            song.url = song.url or entry.url
            song.artwork = song.artwork or entry.artwork
            song.duration = song.duration or entry.duration
    for song in songs.values():
        song.score += 0.25 * (len(song.charts) - 1)
    return sorted(songs.values(), key=lambda s: (-s.score, min(s.charts.values()), s.title.lower()))


@dataclass
class Trending:
    songs: list[TrendingSong]
    updated: float
    charts: list[str]
    errors: dict[str, str] = field(default_factory=dict)  # chart -> why it couldn't be read
    stale: bool = False  # true when this is an older list kept because every chart failed

    def as_dict(self, limit: int | None = None) -> dict:
        return {"updated": self.updated, "charts": self.charts, "errors": self.errors, "stale": self.stale,
                "songs": [s.as_dict() for s in self.songs[:limit]]}


class TrendingCache:
    """The merged list, kept in a JSON file and refreshed when older than ttl."""

    def __init__(self, path: str | Path, charts=DEFAULT_CHARTS, ttl: float = TTL, fetch=None):
        self.path, self.charts, self.ttl, self.fetch = Path(path), tuple(charts), ttl, fetch

    def get(self, refresh: bool = False) -> Trending:
        cached = self._load()
        if cached and not refresh and time.time() - cached.updated < self.ttl and cached.charts == list(self.charts):
            return cached
        fresh = self._fetch()
        if fresh.songs:
            self._save(fresh)
            return fresh
        if cached and cached.charts == list(self.charts):  # every chart failed: an older list beats none
            cached.errors, cached.stale = fresh.errors, True
            return cached
        raise ChartError("no chart could be read: " + "; ".join(f"{c}: {e}" for c, e in fresh.errors.items()))

    def _fetch(self) -> Trending:
        found, errors = {}, {}
        for chart in self.charts:
            try:
                found[chart] = (self.fetch or fetch_chart)(chart)
            except ChartError as exc:
                errors[chart] = str(exc)
        return Trending(merge(found), time.time(), list(self.charts), errors)

    def _load(self) -> Trending | None:
        try:
            data = json.loads(self.path.read_text())
            songs = [TrendingSong(**{k: v for k, v in s.items()}) for s in data["songs"]]
            return Trending(songs, float(data["updated"]), list(data["charts"]), data.get("errors", {}))
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _save(self, trending: Trending) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(trending.as_dict(), indent=1))
        tmp.replace(self.path)
