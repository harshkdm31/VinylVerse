"""Blind rating and the scoreboard.

blind()  copies every accepted preview into blind/ under a neutral name
         (song01_A.mp4, song01_B.mp4 ...), shuffled per song, and writes
         ratings.csv to fill in. Which clip is which model is kept in
         blind/key.json: don't open it until the ratings are done.
summary() combines the run's numbers with the ratings into summary.md and
         summary.json, and recommends a model and a lyrics source.
"""

from __future__ import annotations

import csv
import json
import random
import secrets
import shutil
import statistics
from pathlib import Path

RATING_FIELDS = ("fits_song", "looks_good", "in_sync")
MIN_OK_RATE = 1.0  # the M3 check: every song renders with no manual fixes
MIN_FOUND_RATE = 0.8


def _rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def blind(out: str | Path) -> Path:
    out = Path(out)
    rows = [r for r in _rows(out / "models.jsonl") if r.get("ok") and r.get("preview")]
    if not rows:
        raise ValueError("no previews to rate yet: run the bake-off with previews first")
    folder = out / "blind"
    if (folder / "key.json").exists():
        raise ValueError(f"{folder} already exists; delete it to make a new blind set")
    folder.mkdir(parents=True)
    salt = secrets.token_hex(8)  # so the order can't be guessed from the song ids
    key, sheet = {}, []
    by_song: dict[str, list[dict]] = {}
    for r in rows:
        by_song.setdefault(r["song"], []).append(r)
    for song, items in sorted(by_song.items()):
        rng = random.Random(f"{salt}:{song}")
        rng.shuffle(items)
        for letter, r in zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", items):
            clip = f"{song}_{letter}"
            shutil.copy(out / r["preview"], folder / f"{clip}.mp4")
            key[clip] = r["model"]
            sheet.append({"clip": clip, "song": song, **{f: "" for f in RATING_FIELDS}, "notes": ""})
    (folder / "key.json").write_text(json.dumps(key, indent=1))
    with (folder / "ratings.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, ["clip", "song", *RATING_FIELDS, "notes"])
        writer.writeheader()
        writer.writerows(sheet)
    return folder


def _ratings(out: Path) -> dict[str, list[dict]]:
    """Ratings per model, from blind/ratings.csv and key.json (empty if not rated yet)."""
    folder = out / "blind"
    if not (folder / "ratings.csv").exists() or not (folder / "key.json").exists():
        return {}
    key = json.loads((folder / "key.json").read_text())
    per_model: dict[str, list[dict]] = {}
    with (folder / "ratings.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            scores = {}
            for field in RATING_FIELDS:
                value = (row.get(field) or "").strip()
                if value:
                    v = float(value)
                    if not 1 <= v <= 5:
                        raise ValueError(f"{row['clip']}: {field} must be 1-5, got {value}")
                    scores[field] = v
            if scores and row["clip"] in key:
                per_model.setdefault(key[row["clip"]], []).append(scores)
    return per_model


def _mean(values) -> float | None:
    values = [v for v in values if v is not None]
    return round(statistics.mean(values), 3) if values else None


def summary(out: str | Path) -> dict:
    out = Path(out)
    model_rows, lyric_rows = _rows(out / "models.jsonl"), _rows(out / "lyrics.jsonl")
    if not model_rows and not lyric_rows:
        raise ValueError(f"no results in {out}: run the bake-off first")
    ratings = _ratings(out)
    songs = sorted({r["song"] for r in model_rows})

    models = []
    for model in sorted({r["model"] for r in model_rows}):
        rs = [r for r in model_rows if r["model"] == model]
        rated = ratings.get(model, [])
        per_field = {f: _mean(x.get(f) for x in rated) for f in RATING_FIELDS}
        models.append({
            "model": model,
            "songs": len(rs),
            "ok_rate": round(sum(r.get("ok", False) for r in rs) / len(rs), 3),
            "first_try_rate": round(sum(bool(r.get("first_try")) for r in rs) / len(rs), 3),
            "attempts": _mean(r.get("attempts") for r in rs),
            "tokens": _mean((r.get("input_tokens") or 0) + (r.get("output_tokens") or 0) for r in rs),
            "model_seconds": _mean(r.get("model_seconds") for r in rs),
            "warnings": _mean(r.get("warnings") for r in rs if r.get("ok")),
            "rated_clips": len(rated),
            **{f"rating_{f}": v for f, v in per_field.items()},
            "rating": _mean(per_field.values()),
        })

    sources = []
    for source in sorted({r["source"] for r in lyric_rows}):
        rs = [r for r in lyric_rows if r["source"] == source]
        scored = [r["score"] for r in rs if r.get("score")]
        sources.append({
            "source": source,
            "songs": len(rs),
            "found_rate": round(sum(bool(r.get("found")) for r in rs) / len(rs), 3),
            "synced_rate": round(sum(bool(r.get("synced")) for r in rs) / len(rs), 3),
            "scored_songs": len(scored),
            "wer": _mean(s["wer"] for s in scored),
            "within_half_second": _mean(s.get("within_half_second") for s in scored),
            "seconds": _mean(r.get("seconds") for r in rs),
        })

    result = {"songs": songs, "models": models, "lyrics_sources": sources,
              "recommended_model": _pick_model(models), "recommended_lyrics": _pick_source(sources)}
    (out / "summary.json").write_text(json.dumps(result, indent=1))
    (out / "summary.md").write_text(_markdown(result))
    return result


def _pick_model(models: list[dict]) -> dict:
    ready = [m for m in models if m["ok_rate"] >= MIN_OK_RATE]
    if not ready:
        return {"model": None, "why": f"no model produced a usable scene for every song (needs {MIN_OK_RATE:.0%})"}
    if all(m["rating"] is None for m in ready):
        best = min(ready, key=lambda m: (-(m["first_try_rate"]), m["tokens"] or 0))
        return {"model": best["model"], "why": "no ratings yet: picked on first-try rate, then tokens. "
                                               "Rate the blind clips for a real choice."}
    best = max((m for m in ready if m["rating"] is not None), key=lambda m: (m["rating"], -(m["tokens"] or 0)))
    return {"model": best["model"], "why": f"highest blind rating ({best['rating']:.2f}/5) among models that "
                                           "handled every song"}


def _pick_source(sources: list[dict]) -> dict:
    scored = [s for s in sources if s["wer"] is not None and s["found_rate"] >= MIN_FOUND_RATE]
    if scored:
        best = min(scored, key=lambda s: (s["wer"], -(s["within_half_second"] or 0)))
        return {"source": best["source"], "why": f"lowest word error rate ({best['wer']:.2f}) among sources that "
                                                 f"found lyrics for at least {MIN_FOUND_RATE:.0%} of songs"}
    found = [s for s in sources if s["found_rate"] > 0]
    if found:
        best = max(found, key=lambda s: (s["found_rate"], s["synced_rate"]))
        return {"source": best["source"], "why": "no reference lyrics to score against: picked the source that "
                                                 "found lyrics most often"}
    return {"source": None, "why": "no source found any lyrics"}


def _fmt(v, pct=False) -> str:
    if v is None:
        return "-"
    return f"{v:.0%}" if pct else (f"{v:.2f}" if isinstance(v, float) else str(v))


def _markdown(r: dict) -> str:
    lines = ["# Bake-off results", "", f"{len(r['songs'])} songs.", "", "## Models", "",
             "| Model | Usable | First try | Attempts | Tokens | Seconds | Fits | Looks | In sync | Rating |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for m in r["models"]:
        lines.append(f"| `{m['model']}` | {_fmt(m['ok_rate'], True)} | {_fmt(m['first_try_rate'], True)} | "
                     f"{_fmt(m['attempts'])} | {_fmt(m['tokens'])} | {_fmt(m['model_seconds'])} | "
                     f"{_fmt(m['rating_fits_song'])} | {_fmt(m['rating_looks_good'])} | {_fmt(m['rating_in_sync'])} | "
                     f"{_fmt(m['rating'])} |")
    lines += ["", "## Lyrics sources", "",
              "| Source | Found | Synced | Word error rate | Lines within 0.5 s | Seconds |",
              "| --- | --- | --- | --- | --- | --- |"]
    for s in r["lyrics_sources"]:
        lines.append(f"| `{s['source']}` | {_fmt(s['found_rate'], True)} | {_fmt(s['synced_rate'], True)} | "
                     f"{_fmt(s['wer'])} | {_fmt(s['within_half_second'], True)} | {_fmt(s['seconds'])} |")
    rm, rl = r["recommended_model"], r["recommended_lyrics"]
    lines += ["", "## Recommendation", "",
              f"- Model: {'`' + rm['model'] + '`' if rm['model'] else 'none'}. {rm['why']}.",
              f"- Lyrics: {'`' + rl['source'] + '`' if rl['source'] else 'none'}. {rl['why']}.", ""]
    return "\n".join(lines)
