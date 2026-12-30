import json
import time

import pytest

from vinylverse.discover.charts import ChartError, ChartSong
from vinylverse.discover.trending import TrendingCache, merge, song_key


@pytest.mark.parametrize("a, b", [
    (("Night Drive (feat. Bo)", "Dee"), ("Night Drive", "Dee feat. Bo")),
    (("Last Snow - Remastered 2011", "Ada"), ("last snow", "ADA")),
    (("Café [with Cy]", "Éve & Bo"), ("Cafe", "Eve")),
    (("Rain - Radio Edit", "Eve, Dee"), ("Rain", "Eve")),
])
def test_same_song_from_different_charts(a, b):
    assert song_key(*a) == song_key(*b)


def test_different_songs_stay_apart():
    assert song_key("Rain", "Eve") != song_key("Rain", "Dee")
    assert song_key("With You", "Eve") != song_key("You", "Eve")


def chart(name, *titles):
    return [ChartSong(t, a, i, name) for i, (t, a) in enumerate(titles, 1)]


def test_merge_ranks_songs_on_both_charts_higher():
    songs = merge({"apple:us": chart("apple:us", ("A", "x"), ("B", "y"), ("C", "z")),
                   "deezer:0": chart("deezer:0", ("Q", "q"), ("C (feat. k)", "z"))})
    assert [s.title for s in songs][:2] == ["C", "A"]
    assert songs[0].charts == {"apple:us": 3, "deezer:0": 2}


def fake(results):
    calls = []

    def fetch(name):
        calls.append(name)
        value = results[name]
        if isinstance(value, Exception):
            raise value
        return value
    return fetch, calls


def test_cache_refreshes_only_when_old(tmp_path):
    fetch, calls = fake({"apple:us": chart("apple:us", ("A", "x")), "deezer:0": chart("deezer:0", ("B", "y"))})
    cache = TrendingCache(tmp_path / "trending.json", ttl=3600, fetch=fetch)
    first = cache.get()
    assert [s.title for s in first.songs] == ["A", "B"] and len(calls) == 2
    assert cache.get().updated == first.updated and len(calls) == 2  # from the file
    cache.get(refresh=True)
    assert len(calls) == 4
    data = json.loads((tmp_path / "trending.json").read_text())
    data["updated"] = time.time() - 7200
    (tmp_path / "trending.json").write_text(json.dumps(data))
    cache.get()
    assert len(calls) == 6


def test_one_failing_chart_is_reported_not_fatal(tmp_path):
    fetch, _ = fake({"apple:us": chart("apple:us", ("A", "x")), "deezer:0": ChartError("deezer down")})
    got = TrendingCache(tmp_path / "t.json", fetch=fetch).get()
    assert [s.title for s in got.songs] == ["A"] and got.errors == {"deezer:0": "deezer down"}


def test_every_chart_failing_keeps_the_old_list(tmp_path):
    good, _ = fake({"apple:us": chart("apple:us", ("A", "x")), "deezer:0": []})
    TrendingCache(tmp_path / "t.json", fetch=good).get()
    down, _ = fake({"apple:us": ChartError("a"), "deezer:0": ChartError("b")})
    got = TrendingCache(tmp_path / "t.json", fetch=down).get(refresh=True)
    assert got.stale and [s.title for s in got.songs] == ["A"] and set(got.errors) == {"apple:us", "deezer:0"}
    with pytest.raises(ChartError, match="no chart could be read"):
        TrendingCache(tmp_path / "other.json", fetch=down).get()
