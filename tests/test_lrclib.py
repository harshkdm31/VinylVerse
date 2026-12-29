import urllib.parse

import pytest

from fake_server import FakeServer
from vinylverse.lyrics import lrclib
from vinylverse.lyrics.lrclib import USER_AGENT, LyricsError, fetch

SYNCED = {"id": 1, "trackName": "Song", "artistName": "Band", "duration": 200, "instrumental": False,
          "plainLyrics": "one\ntwo", "syncedLyrics": "[00:10.00] one\n[00:14.50] two"}
NOT_FOUND = {"code": 404, "name": "TrackNotFound", "message": "Failed to find specified track"}


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(lrclib, "sleep", lambda s: None)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    holder = {}

    def start(responses):
        holder["s"] = FakeServer(responses)
        monkeypatch.setenv("LRCLIB_BASE_URL", holder["s"].url)
        return holder["s"]

    yield start
    if "s" in holder:
        holder["s"].close()


def query(req):
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(req["path"]).query))


def test_exact_match_with_synced_lyrics(server):
    s = server([(200, SYNCED, None)])
    lyrics = fetch("Song", "Band", duration=199.6)
    assert lyrics.synced and [l.text for l in lyrics.lines] == ["one", "two"]
    assert lyrics.lines[0].start == 10.0 and lyrics.text == "one\ntwo"
    req = s.requests[0]
    assert req["path"].startswith("/api/get?") and req["headers"]["user-agent"] == USER_AGENT
    assert query(req) == {"track_name": "Song", "artist_name": "Band", "duration": "200"}


def test_falls_back_to_search_and_prefers_synced_and_close_length(server):
    results = [dict(SYNCED, id=2, duration=320), dict(SYNCED, id=3, syncedLyrics="", duration=201),
               dict(SYNCED, id=4, duration=202, syncedLyrics="[00:01.00] best")]
    s = server([(404, NOT_FOUND, None), (200, results, None)])
    lyrics = fetch("Song", "Band", duration=200)
    assert [l.text for l in lyrics.lines] == ["best"]
    assert s.requests[1]["path"].startswith("/api/search?") and "duration" not in query(s.requests[1])


def test_plain_only_and_instrumental(server):
    server([(200, dict(SYNCED, syncedLyrics=None), None)])
    plain = fetch("Song", "Band")
    assert not plain.synced and plain.text == "one\ntwo"


def test_instrumental(server):
    server([(200, dict(SYNCED, instrumental=True, plainLyrics=None, syncedLyrics=None), None)])
    assert fetch("Song", "Band").instrumental


def test_nothing_found(server):
    server([(404, NOT_FOUND, None), (200, [], None)])
    assert fetch("Nope", "Nobody") is None


def test_rate_limit_is_retried(server):
    s = server([(429, {}, {"retry-after": "1"}), (200, SYNCED, None)])
    assert fetch("Song", "Band").synced and len(s.requests) == 2


def test_needs_title_and_artist():
    with pytest.raises(LyricsError, match="title and an artist"):
        fetch("Song", "")
