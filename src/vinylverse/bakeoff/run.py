"""Run the bake-off: every song through every lyrics source and every model.

Layout under the output folder:

  songs/<id>/                   analysis, shared by all models (timing.json, segment.wav)
  songs/<id>/models/<model>/    each model's scene.py, plan.md, director.json, preview.mp4
  lyrics.jsonl                  one row per song and lyrics source
  models.jsonl                  one row per song and model

Rows are appended as they finish, so a stopped run picks up where it left
off. Every model gets the same lyrics for a song: your reference if you
gave one, else the first source that found some.
"""

from __future__ import annotations

import json
import re
import shutil
import time
from collections.abc import Callable
from pathlib import Path

from ..lyrics.lines import looks_like_lrc, parse_lrc
from ..lyrics.lrclib import Lyrics, LyricsError
from .lyrics_score import score
from .manifest import Manifest, Song


def slug(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", model)


def done_rows(path: Path, keys: tuple[str, ...]) -> set[tuple]:
    if not path.exists():
        return set()
    out = set()
    for line in path.read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            out.add(tuple(row.get(k) for k in keys))
    return out


def append_row(path: Path, row: dict) -> None:
    with path.open("a") as f:
        f.write(json.dumps(row) + "\n")


def reference_lyrics(song: Song) -> Lyrics | None:
    if not song.lyrics_reference:
        return None
    text = song.lyrics_reference.read_text(encoding="utf-8", errors="replace")
    return Lyrics("reference", parse_lrc(text)) if looks_like_lrc(text) else Lyrics("reference", plain=text.strip())


def run_bakeoff(manifest: Manifest, models: list[str], lyrics_sources: list[str], out: str | Path,
                previews: bool = True, scale: float = 0.35, attempts: int = 4,
                connect: Callable | None = None, log: Callable[[str], None] = print) -> Path:
    from ..director import connect as default_connect

    connect = connect or default_connect
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    lyrics_log, models_log = out / "lyrics.jsonl", out / "models.jsonl"
    lyrics_done = done_rows(lyrics_log, ("song", "source"))
    models_done = done_rows(models_log, ("song", "model"))

    for n, song in enumerate(manifest.songs, 1):
        log(f"[{n}/{len(manifest.songs)}] {song.id}" + (f" - {song.title}" if song.title else ""))
        folder = out / "songs" / song.id
        try:
            _analyse(song, folder, log)
        except Exception as exc:  # one bad song must not stop the run
            log(f"  analysis failed: {exc}")
            for model in models:
                if (song.id, model) not in models_done:
                    append_row(models_log, {"song": song.id, "model": model, "ok": False, "stage": "analysis",
                                            "error": str(exc)})
            continue

        reference = reference_lyrics(song)
        chosen = reference
        for source in lyrics_sources:
            found, row = _try_lyrics(source, song, folder, reference)
            if (song.id, source) not in lyrics_done:
                append_row(lyrics_log, row)
            log(f"  lyrics {source}: " + (row.get("error") or f"{row['lines']} lines"
                                          + (f", WER {row['score']['wer']:.2f}" if row.get("score") else "")))
            if chosen is None and found is not None and not found.instrumental and found.text.strip():
                chosen = found

        for model in models:
            if (song.id, model) in models_done:
                log(f"  {model}: done earlier")
                continue
            row = _direct_one(song, folder, model, chosen, connect, attempts, previews, scale, log)
            append_row(models_log, row)
    return out


def _analyse(song: Song, folder: Path, log) -> None:
    if (folder / "timing.json").exists() and (folder / "segment.wav").exists():
        return
    import soundfile as sf

    from ..audio.timing import analyse, write_timing

    folder.mkdir(parents=True, exist_ok=True)
    timing, segment = analyse(song.audio, start=song.start, end=song.end, tempo_scale=song.tempo_scale)
    write_timing(timing, folder / "timing.json")
    sf.write(str(folder / "segment.wav"), segment.samples, segment.sr)
    log(f"  analysed: {timing['bpm']:.0f} BPM, segment {timing['segment']['start']:.1f}-"
        f"{timing['segment']['end']:.1f} s")


def _try_lyrics(source: str, song: Song, folder: Path, reference: Lyrics | None) -> tuple[Lyrics | None, dict]:
    from ..lyrics.stage import get_lyrics

    row = {"song": song.id, "source": source}
    start = time.perf_counter()
    try:
        found = get_lyrics(source, folder, title=song.title, artist=song.artist)
    except (LyricsError, OSError) as exc:
        row.update(found=False, error=str(exc), seconds=round(time.perf_counter() - start, 2))
        return None, row
    row.update(found=found is not None, seconds=round(time.perf_counter() - start, 2),
               synced=bool(found and found.synced), instrumental=bool(found and found.instrumental),
               lines=len(found.lines) if found else 0)
    if reference is not None:
        row["score"] = score(reference, found).as_dict()
    return found, row


def _direct_one(song: Song, folder: Path, model: str, lyrics: Lyrics | None, connect, attempts: int,
                previews: bool, scale: float, log) -> dict:
    from ..director.brief import SongInfo
    from ..director.direct import DirectorError, direct
    from ..director.llm import LLMError
    from ..director.report import write_direction, write_failure

    mfolder = folder / "models" / slug(model)
    mfolder.mkdir(parents=True, exist_ok=True)
    timing = json.loads((folder / "timing.json").read_text())
    info = SongInfo(song.title, song.artist, lyrics.text if lyrics else "", song.hint)
    row = {"song": song.id, "model": model, "lyrics": lyrics.source if lyrics else "none"}
    try:
        result = direct(timing, info, connect(model), max_attempts=attempts)
    except (DirectorError, LLMError) as exc:
        if isinstance(exc, DirectorError):
            write_failure(exc, mfolder)
            row.update(_attempt_stats(exc.attempts))
        row.update(ok=False, stage="director", error=str(exc))
        log(f"  {model}: failed ({str(exc)[:80]})")
        return row
    report = write_direction(result, mfolder)
    row.update(ok=True, title=result.spec.title, template=result.spec.template, palette=result.spec.palette,
               warnings=len(result.warnings), **_attempt_stats(result.attempts))
    log(f"  {model}: ok after {report['attempts']} attempt(s), {result.spec.template}")
    if previews:
        try:
            row["preview"] = str(_preview(folder, mfolder, scale).relative_to(folder.parent.parent))
        except Exception as exc:
            row["preview_error"] = str(exc)
    return row


def _attempt_stats(attempts) -> dict:
    return {
        "attempts": len(attempts),
        "first_try": bool(attempts) and not attempts[0].problems and attempts[0].stage == "",
        "failed_gates": [a.stage for a in attempts if a.stage],
        "input_tokens": sum(a.input_tokens for a in attempts),
        "output_tokens": sum(a.output_tokens for a in attempts),
        "model_seconds": round(sum(a.seconds for a in attempts), 2),
    }


def _preview(folder: Path, mfolder: Path, scale: float) -> Path:
    from ..clock import Clock
    from ..panel import CodePanel
    from ..render import FrameSpec, panel_size
    from ..scenes import load_scene, scripted
    from ..scenes.palettes import palette
    from ..video import mux_audio, render_clip

    clock = Clock.load(folder / "timing.json")
    spec = FrameSpec().scaled(scale)
    scene = load_scene((mfolder / "scene.py").read_text(), clock)
    code = CodePanel(scene, clock, *panel_size(spec), accent=palette(scene.palette).ripple, name="scene.py")
    silent = mfolder / "preview_silent.mp4"
    render_clip(clock, scripted(scene), silent, spec, panel=code.render)
    final = mux_audio(silent, folder / "segment.wav", mfolder / "preview.mp4")
    silent.unlink(missing_ok=True)
    return final


def reset(out: str | Path) -> None:
    """Forget earlier results (keeps the song analyses)."""
    out = Path(out)
    for name in ("lyrics.jsonl", "models.jsonl"):
        (out / name).unlink(missing_ok=True)
    for models in (out / "songs").glob("*/models"):
        shutil.rmtree(models, ignore_errors=True)
