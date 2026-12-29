import json

import pytest

from vinylverse.bakeoff.manifest import ManifestError, load_manifest


def write(tmp_path, songs, name="set"):
    for s in songs:
        for key in ("audio", "lyrics_reference"):
            if s.get(key) and not s.get(f"_{key}_missing"):
                (tmp_path / s[key]).write_text("x")
    clean = [{k: v for k, v in s.items() if not k.startswith("_")} for s in songs]
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"name": name, "songs": clean}))
    return path


def test_loads_songs_with_paths_relative_to_the_manifest(tmp_path):
    path = write(tmp_path, [{"id": "a", "audio": "a.mp3", "title": "T", "artist": "A", "lyrics_reference": "a.lrc"},
                            {"id": "b", "audio": "b.mp3", "tempo_scale": 2, "hint": "neon"}])
    m = load_manifest(path)
    assert m.name == "set" and [s.id for s in m.songs] == ["a", "b"]
    assert m.songs[0].audio == tmp_path / "a.mp3" and m.songs[0].lyrics_reference == tmp_path / "a.lrc"
    assert m.songs[1].tempo_scale == 2 and m.songs[1].hint == "neon"
    assert any("2 songs; the plan is 10" in w for w in m.warnings)
    assert any("no title/artist for b" in w for w in m.warnings)


@pytest.mark.parametrize("songs, words", [
    ([{"id": "a", "audio": "a.mp3", "_audio_missing": True}], "not found"),
    ([{"id": "a", "audio": "a.mp3"}, {"id": "a", "audio": "a.mp3"}], "used twice"),
    ([{"id": "bad id!", "audio": "a.mp3"}], "id must be"),
    ([{"id": "a", "audio": "a.mp3", "tempo_scale": 3}], "tempo_scale"),
    ([{"id": "a", "audio": "a.mp3", "lyrics_reference": "a.lrc", "_lyrics_reference_missing": True}], "lyrics_reference"),
    ([], "non-empty"),
])
def test_problems(tmp_path, songs, words):
    with pytest.raises(ManifestError, match=words):
        load_manifest(write(tmp_path, songs))


def test_example_manifest_is_well_formed():
    from pathlib import Path

    data = json.loads((Path(__file__).resolve().parent.parent / "docs" / "bakeoff-songs.example.json").read_text())
    assert len(data["songs"]) == 10 and len({s["id"] for s in data["songs"]}) == 10
