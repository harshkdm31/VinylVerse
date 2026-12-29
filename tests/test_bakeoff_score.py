import csv
import json

import pytest

from vinylverse.bakeoff.score import blind, summary
from vinylverse.cli import main


def write_rows(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


@pytest.fixture
def out(tmp_path):
    for song in ("s1", "s2"):
        for m in ("a", "b"):
            clip = tmp_path / "songs" / song / "models" / m / "preview.mp4"
            clip.parent.mkdir(parents=True)
            clip.write_bytes(f"{song}{m}".encode())
    write_rows(tmp_path / "models.jsonl", [
        {"song": "s1", "model": "p:a", "ok": True, "first_try": True, "attempts": 1, "input_tokens": 3000,
         "output_tokens": 500, "model_seconds": 8, "warnings": 0, "preview": "songs/s1/models/a/preview.mp4"},
        {"song": "s1", "model": "p:b", "ok": True, "first_try": False, "attempts": 2, "input_tokens": 6000,
         "output_tokens": 900, "model_seconds": 14, "warnings": 1, "preview": "songs/s1/models/b/preview.mp4"},
        {"song": "s2", "model": "p:a", "ok": True, "first_try": True, "attempts": 1, "input_tokens": 3000,
         "output_tokens": 400, "model_seconds": 7, "warnings": 0, "preview": "songs/s2/models/a/preview.mp4"},
        {"song": "s2", "model": "p:b", "ok": True, "first_try": True, "attempts": 1, "input_tokens": 3000,
         "output_tokens": 450, "model_seconds": 9, "warnings": 0, "preview": "songs/s2/models/b/preview.mp4"},
    ])
    write_rows(tmp_path / "lyrics.jsonl", [
        {"song": "s1", "source": "lrclib", "found": True, "synced": True, "seconds": 0.4,
         "score": {"wer": 0.05, "within_half_second": 0.9}},
        {"song": "s2", "source": "lrclib", "found": False, "synced": False, "seconds": 0.3},
        {"song": "s1", "source": "whisper:small", "found": True, "synced": True, "seconds": 40,
         "score": {"wer": 0.32, "within_half_second": 0.6}},
        {"song": "s2", "source": "whisper:small", "found": True, "synced": True, "seconds": 38},
    ])
    return tmp_path


def rate(out, by_model):
    folder = out / "blind"
    key = json.loads((folder / "key.json").read_text())
    rows = list(csv.DictReader((folder / "ratings.csv").open()))
    for row in rows:
        row.update(dict(zip(("fits_song", "looks_good", "in_sync"), map(str, by_model[key[row["clip"]]]))))
    with (folder / "ratings.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)


def test_blind_set_hides_which_model_made_which_clip(out):
    folder = blind(out)
    clips = sorted(p.name for p in folder.glob("*.mp4"))
    assert clips == ["s1_A.mp4", "s1_B.mp4", "s2_A.mp4", "s2_B.mp4"]
    key = json.loads((folder / "key.json").read_text())
    assert sorted(key.values()) == ["p:a", "p:a", "p:b", "p:b"]
    header = (folder / "ratings.csv").read_text().splitlines()[0]
    assert header == "clip,song,fits_song,looks_good,in_sync,notes" and "p:a" not in (folder / "ratings.csv").read_text()
    with pytest.raises(ValueError, match="already exists"):
        blind(out)


def test_summary_before_ratings_picks_on_reliability(out):
    r = summary(out)
    a, b = r["models"]
    assert a["ok_rate"] == 1.0 and a["first_try_rate"] == 1.0 and b["first_try_rate"] == 0.5
    assert a["rating"] is None and r["recommended_model"]["model"] == "p:a"
    assert "no ratings yet" in r["recommended_model"]["why"]
    lrc, wh = r["lyrics_sources"]
    assert lrc["found_rate"] == 0.5 and wh["found_rate"] == 1.0
    # lrclib is more accurate but found lyrics for only half the songs; whisper found them all.
    assert r["recommended_lyrics"]["source"] == "whisper:small"
    assert "| `p:a` | 100% | 100% |" in (out / "summary.md").read_text()


def test_ratings_decide_the_model(out):
    blind(out)
    rate(out, {"p:a": (3, 3, 4), "p:b": (5, 4, 5)})
    r = summary(out)
    assert r["recommended_model"]["model"] == "p:b" and "4.67/5" in r["recommended_model"]["why"]


def test_a_model_that_fails_a_song_is_not_recommended(out):
    rows = [json.loads(line) for line in (out / "models.jsonl").read_text().splitlines()]
    rows[3]["ok"] = False
    write_rows(out / "models.jsonl", rows)
    blind(out)
    rate(out, {"p:a": (3, 3, 3), "p:b": (5, 5, 5)})
    assert summary(out)["recommended_model"]["model"] == "p:a"


def test_bad_rating_is_reported(out):
    blind(out)
    rate(out, {"p:a": (9, 3, 3), "p:b": (5, 5, 5)})
    with pytest.raises(ValueError, match="must be 1-5"):
        summary(out)


def test_cli_steps(out, capsys):
    assert main(["bakeoff", "blind", "-o", str(out)]) == 0
    assert "don't open key.json" in capsys.readouterr().out
    assert main(["bakeoff", "score", "-o", str(out)]) == 0
    assert "# Bake-off results" in capsys.readouterr().out
    assert main(["bakeoff", "score", "-o", str(out / "nowhere")]) == 1
