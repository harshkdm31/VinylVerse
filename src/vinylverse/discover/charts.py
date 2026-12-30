"""Live chart sources. Each returns the songs on a chart, best first.

apple    Apple Music's most-played songs for a country (public RSS feed, no key)
deezer   Deezer's top tracks (public API, no key)

Both are free, need no account and return only names and positions; the
audio previews they also list are never used.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass

from .. import __version__

USER_AGENT = f"VinylVerse/{__version__} (https://github.com/harshkdm31/VinylVerse)"
TIMEOUT = 15.0
APPLE_URL = "https://rss.marketingtools.apple.com/api/v2/{country}/music/most-played/{limit}/songs.json"
DEEZER_URL = "https://api.deezer.com/chart/{chart}/tracks?limit={limit}"
sleep = time.sleep  # replaced in tests


class ChartError(RuntimeError):
    pass


@dataclass
class ChartSong:
    title: str
    artist: str
    rank: int  # 1 = top of the chart
    source: str  # which chart, e.g. "apple:us"
    url: str = ""  # the song's page on that service
    duration: float | None = None  # seconds, when the chart says
    artwork: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


def apple(country: str = "us", limit: int = 50, base: str | None = None) -> list[ChartSong]:
    country = country.lower()
    if len(country) != 2 or not country.isalpha():
        raise ChartError(f"country must be a two-letter code like us or in, not '{country}'")
    url = (base or APPLE_URL).format(country=country, limit=_clamp(limit, 10, 100))
    feed = _get_json(url).get("feed") or {}
    songs = []
    for i, item in enumerate(feed.get("results") or [], 1):
        if item.get("kind", "songs") != "songs" or not item.get("name") or not item.get("artistName"):
            continue
        songs.append(ChartSong(item["name"], item["artistName"], i, f"apple:{country}", item.get("url", ""),
                               artwork=item.get("artworkUrl100", "")))
    return songs


def deezer(chart: int = 0, limit: int = 50, base: str | None = None) -> list[ChartSong]:
    url = (base or DEEZER_URL).format(chart=int(chart), limit=_clamp(limit, 10, 100))
    body = _get_json(url)
    if "error" in body:
        raise ChartError(f"Deezer said: {body['error'].get('message', body['error'])}")
    songs = []
    for i, item in enumerate(body.get("data") or [], 1):
        artist = (item.get("artist") or {}).get("name")
        title = item.get("title_short") or item.get("title")
        if not title or not artist:
            continue
        artwork = (item.get("album") or {}).get("cover_medium", "")
        songs.append(ChartSong(title, artist, int(item.get("position") or i), f"deezer:{chart}",
                               item.get("link", ""), float(item["duration"]) if item.get("duration") else None,
                               artwork))
    return songs


SOURCES: dict[str, Callable[..., list[ChartSong]]] = {"apple": apple, "deezer": deezer}


def fetch_chart(spec: str, limit: int = 50) -> list[ChartSong]:
    """A chart by name: "apple" or "apple:in" (a country), "deezer" or "deezer:0" (a chart id)."""
    name, _, arg = spec.partition(":")
    if name == "apple":
        return apple(arg or "us", limit)
    if name == "deezer":
        if arg and not arg.isdigit():
            raise ChartError(f"a Deezer chart is a number, not '{arg}'")
        return deezer(int(arg or 0), limit)
    raise ChartError(f"unknown chart '{name}'; use {' or '.join(SOURCES)}")


def _clamp(n: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, int(n)))


def _get_json(url: str, retries: int = 3) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                sleep(2 ** attempt)
                continue
            raise ChartError(f"{urllib.parse.urlsplit(url).netloc} answered {exc.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if attempt < retries - 1:
                sleep(2 ** attempt)
                continue
            raise ChartError(f"couldn't reach {urllib.parse.urlsplit(url).netloc}: {exc}") from None
        except ValueError:
            raise ChartError(f"{urllib.parse.urlsplit(url).netloc} sent something that isn't JSON") from None
    raise ChartError("unreachable")
