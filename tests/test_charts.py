import pytest

from fake_server import FakeServer
from vinylverse.discover import charts
from vinylverse.discover.charts import ChartError, apple, deezer, fetch_chart

APPLE = {"feed": {"title": "Top Songs", "country": "us", "results": [
    {"artistName": "Ada", "id": "1", "name": "Last Snow", "kind": "songs", "url": "https://music.example/1",
     "artworkUrl100": "https://img.example/1.jpg"},
    {"artistName": "Bo", "id": "2", "name": "", "kind": "songs"},
    {"artistName": "Cy", "id": "3", "name": "Neon", "kind": "songs"},
]}}
DEEZER = {"data": [
    {"id": 9, "title": "Night Drive (Radio Edit)", "title_short": "Night Drive", "duration": 201, "position": 1,
     "link": "https://deezer.example/9", "preview": "https://cdn.example/9.mp3",
     "artist": {"name": "Dee"}, "album": {"title": "N", "cover_medium": "https://img.example/9.jpg"}},
    {"id": 8, "title": "Rain", "duration": 0, "position": 2, "artist": {"name": "Eve"}},
], "total": 2}


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setattr(charts, "sleep", lambda s: None)


def test_apple_feed():
    server = FakeServer([(200, APPLE, None)])
    songs = apple("IN", limit=5, base=server.url + "/{country}/{limit}.json")
    assert server.requests[0]["path"] == "/in/10.json"  # limits are clamped to what the feed allows
    assert "VinylVerse/" in server.requests[0]["headers"]["user-agent"]
    assert [(s.title, s.artist, s.rank, s.source) for s in songs] == [("Last Snow", "Ada", 1, "apple:in"),
                                                                      ("Neon", "Cy", 3, "apple:in")]
    assert songs[0].artwork.endswith("1.jpg") and songs[0].duration is None
    server.close()


def test_deezer_chart_never_keeps_the_preview():
    server = FakeServer([(200, DEEZER, None)])
    songs = deezer(0, base=server.url + "/chart/{chart}?limit={limit}")
    assert [(s.title, s.artist, s.rank, s.duration) for s in songs] == [("Night Drive", "Dee", 1, 201.0),
                                                                        ("Rain", "Eve", 2, None)]
    assert "preview" not in str([s.as_dict() for s in songs])
    server.close()


def test_errors_are_readable():
    server = FakeServer([(503, {}, None), (503, {}, None), (503, {}, None), (200, {"error": {"message": "quota"}}, None)])
    with pytest.raises(ChartError, match="answered 503"):
        apple(base=server.url + "/{country}/{limit}")
    with pytest.raises(ChartError, match="Deezer said: quota"):
        deezer(base=server.url + "/{chart}/{limit}")
    server.close()
    with pytest.raises(ChartError, match="couldn't reach"):
        apple(base="http://127.0.0.1:9/{country}/{limit}")


def test_retries_then_succeeds():
    server = FakeServer([(429, {}, None), (200, APPLE, None)])
    assert len(apple(base=server.url + "/{country}/{limit}")) == 2
    server.close()


@pytest.mark.parametrize("spec, words", [("spotify", "unknown chart"), ("apple:usa", "two-letter"),
                                         ("deezer:pop", "is a number")])
def test_chart_names(spec, words):
    with pytest.raises(ChartError, match=words):
        fetch_chart(spec)
