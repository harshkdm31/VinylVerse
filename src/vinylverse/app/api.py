"""The HTTP API: upload a song, follow the job, download the clip.

  POST   /jobs               upload audio and options -> a queued job
  GET    /jobs               recent jobs, newest first
  GET    /jobs/{id}          one job: status, stage, progress, message, files ready
  POST   /jobs/{id}/again    a new job from the same song and segment, with changed options
  GET    /jobs/{id}/files/{name}   download an output (clip.mp4, preview.png, scene.py, ...)
  DELETE /jobs/{id}          remove a finished job and its files
  GET    /health             is the API up, and which queue it uses
  GET    /trending           songs trending now on live charts (cached for six hours)
  GET    /options            the choices a client can offer (scenes, lyrics sources, default model)

With VINYLVERSE_API_TOKEN set, every endpoint but /health needs
"Authorization: Bearer <token>". Without it, the API is open to anyone who
can reach it, which is fine on 127.0.0.1 and nowhere else.
"""

from __future__ import annotations

import hmac
import os
import re
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse

from ..audio.ingest import ALLOWED_SUFFIXES, MAX_SECONDS, MIN_SECONDS, AudioError, probe_duration
from ..scenes.scripted import EXAMPLES
from ..discover.charts import ChartError
from ..discover.segment import SEGMENT_MODES, parse_clock
from ..discover.trending import TrendingCache, charts_from_env
from .pipeline import OUTPUTS
from .queue import Queue, make_queue
from .store import JobStore
from .upkeep import Janitor, fail_orphans

CHUNK = 1024 * 1024
MEDIA_TYPES = {".mp4": "video/mp4", ".png": "image/png", ".py": "text/plain; charset=utf-8",
               ".md": "text/markdown; charset=utf-8", ".json": "application/json"}
LYRICS_SOURCES = ("none", "auto", "lrclib", "whisper:tiny", "whisper:base", "whisper:small")


def _env(name: str, default: str):
    return field(default_factory=lambda: os.environ.get(name, default))


@dataclass
class Settings:
    """Read from the environment when made, so a running process picks up what it was started with."""

    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("VINYLVERSE_DATA", "data")))
    max_upload_mb: int = field(default_factory=lambda: int(os.environ.get("VINYLVERSE_MAX_UPLOAD_MB", "100")))
    keep_days: float = field(default_factory=lambda: float(os.environ.get("VINYLVERSE_KEEP_DAYS", "7")))  # 0 = keep
    max_waiting: int = field(default_factory=lambda: int(os.environ.get("VINYLVERSE_MAX_WAITING", "20")))
    token: str = _env("VINYLVERSE_API_TOKEN", "")
    charts: tuple = field(default_factory=charts_from_env)


def examples() -> list[str]:
    return sorted(p.stem for p in EXAMPLES.glob("*.py"))


def create_app(settings: Settings | None = None, queue: Queue | None = None) -> FastAPI:
    settings = settings or Settings()
    store = JobStore(settings.data_dir)
    queue = queue or make_queue(store)
    if queue.kind == "local":
        fail_orphans(store)

    @asynccontextmanager
    async def lifespan(app):
        janitor = Janitor(store, settings.keep_days)
        janitor.start()
        yield
        janitor.stop()

    def check_token(request: Request) -> None:
        if not settings.token or request.url.path == "/health":
            return
        given = request.headers.get("authorization", "")
        scheme, _, value = given.partition(" ")
        if scheme.lower() != "bearer" or not hmac.compare_digest(value.strip().encode(), settings.token.encode()):
            raise HTTPException(401, "missing or wrong API token", headers={"WWW-Authenticate": "Bearer"})

    app = FastAPI(title="VinylVerse", version="0.1.0", lifespan=lifespan, dependencies=[Depends(check_token)],
                  description="Upload a song, get a beat-synced ASCII-art vinyl clip.")

    @app.middleware("http")
    async def safety_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        return response
    app.state.store, app.state.queue, app.state.settings = store, queue, settings

    @app.get("/health")
    def health():
        return {"ok": True, "queue": queue.kind}

    trending = TrendingCache(settings.data_dir / "trending.json", settings.charts)
    trending_lock = threading.Lock()
    last_refresh = [0.0]

    @app.get("/trending")
    def trending_now(limit: int = Query(25, ge=1, le=100), refresh: bool = False):
        """Songs trending now, merged from live charts. Upload one you own to make a clip of its hook."""
        with trending_lock:  # one chart fetch at a time; others wait for its result
            force = refresh and time.time() - last_refresh[0] > 600  # at most one forced refresh per 10 min
            try:
                found = trending.get(refresh=force)
            except ChartError as exc:
                raise HTTPException(503, f"the charts can't be read right now: {exc}") from None
            if force:
                last_refresh[0] = time.time()
        return found.as_dict(limit)

    @app.get("/options")
    def choices():
        return {"examples": examples(), "lyrics_sources": list(LYRICS_SOURCES), "segments": list(SEGMENT_MODES),
                "default_model": os.environ.get("VINYLVERSE_MODEL", ""), "max_upload_mb": settings.max_upload_mb}

    @app.post("/jobs", status_code=202)
    async def create_job(
        audio: UploadFile = File(..., description="MP3, WAV, M4A, FLAC or OGG, 15 s to 10 min"),
        title: str = Form(""),
        artist: str = Form(""),
        hint: str = Form(""),
        scene: str = Form("example:classic", description='"director" or "example:<name>"'),
        model: str = Form("", description="director model as provider:model; empty = the server's default"),
        lyrics_source: str = Form("auto"),
        start: float | None = Form(None),
        end: float | None = Form(None),
        tempo_scale: float = Form(1),
        scale: float = Form(1.0, description="frame size, 1 = 1080x1920; 0.5 for a quick preview"),
        segment: str = Form("auto", description='"auto" (loudest part or drop) or "hook" (the chorus, from the '
                                                 'synced lyrics; needs title and artist)'),
        sound_start: str = Form("", description="where a trending sound starts (42 or 0:42); opens the segment there"),
    ):
        options = _options(title, artist, hint, scene, model, lyrics_source, start, end, tempo_scale, scale,
                           segment, sound_start)
        room()
        suffix = Path(audio.filename or "").suffix.lower()
        if suffix not in ALLOWED_SUFFIXES:
            raise HTTPException(400, f"unsupported file type {suffix or '(none)'}; use one of "
                                     + ", ".join(sorted(ALLOWED_SUFFIXES)))
        job = store.create({**options, "audio": f"input{suffix}", "filename": Path(audio.filename).name[:120]})
        target = store.folder(job.id) / f"input{suffix}"
        try:
            await _save_upload(audio, target, settings.max_upload_mb * CHUNK)
            seconds = probe_duration(target)
            if seconds > MAX_SECONDS or seconds < MIN_SECONDS:
                raise HTTPException(400, f"the song is {seconds:.0f} s; it must be {MIN_SECONDS:.0f} s to "
                                         f"{MAX_SECONDS // 60} min")
        except AudioError as exc:
            store.delete(job.id)
            raise HTTPException(400, str(exc)) from None
        except HTTPException:
            store.delete(job.id)
            raise
        queue.submit(job.id)
        return view(job.id)

    @app.post("/jobs/{job_id}/again", status_code=202)
    def again(
        job_id: str,
        scene: str | None = Form(None),
        model: str | None = Form(None),
        hint: str | None = Form(None),
        title: str | None = Form(None),
        artist: str | None = Form(None),
        scale: float | None = Form(None),
    ):
        """Regenerate (same options, a fresh scene) or tweak (change the scene, hint or size).

        The new job reuses this job's analysis, segment and lyrics, so it skips straight to the scene."""
        parent = found(job_id)
        room()
        if parent.status in ("queued", "running"):
            raise HTTPException(409, f"the job is {parent.status}; wait for it to finish")
        if not (store.folder(parent.id) / "timing.json").is_file():
            raise HTTPException(409, "this job never got past analysing the song; upload it again")
        old = parent.options
        changed = {k: v for k, v in dict(scene=scene, model=model, hint=hint, title=title, artist=artist,
                                         scale=scale).items() if v is not None}
        merged = {**old, **changed}
        options = _options(merged.get("title", ""), merged.get("artist", ""), merged.get("hint", ""),
                           merged.get("scene", "example:classic"), merged.get("model", ""),
                           old.get("lyrics_source", "none"), old.get("start"), old.get("end"),
                           old.get("tempo_scale", 1), merged.get("scale", 1.0), old.get("segment", "auto"),
                           old.get("sound_start"))
        child = store.create({**options, "audio": old.get("audio"), "filename": old.get("filename", ""),
                              "redirect": True}, parent=parent.id)
        queue.submit(child.id)
        return view(child.id)

    @app.get("/jobs")
    def list_jobs(limit: int = Query(20, ge=1, le=200)):
        return {"jobs": [_view(store, job) for job in store.list(limit)], "queued": store.count("queued")}

    @app.get("/jobs/{job_id}")
    def get_job(job_id: str):
        return view(job_id)

    @app.get("/jobs/{job_id}/files/{name}")
    def get_file(job_id: str, name: str, download: bool = False):
        job = found(job_id)
        if name not in OUTPUTS:  # only the named outputs, never the upload or anything else in the folder
            raise HTTPException(404, "no such file")
        path = store.folder(job.id) / name
        if not path.is_file():
            raise HTTPException(404, f"{name} isn't ready yet" if job.status in ("queued", "running")
                                else f"this job has no {name}")
        filename = _download_name(job, name) if download else None
        return FileResponse(path, media_type=MEDIA_TYPES[path.suffix], filename=filename,
                            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @app.delete("/jobs/{job_id}", status_code=204)
    def delete_job(job_id: str):
        job = found(job_id)
        if job.status in ("queued", "running"):
            raise HTTPException(409, f"the job is {job.status}; delete it once it has finished")
        store.delete(job_id)

    def room() -> None:
        if store.count("queued") >= settings.max_waiting:
            raise HTTPException(429, "too many jobs are waiting; try again in a few minutes",
                                headers={"Retry-After": "60"})

    def found(job_id: str):
        job = store.get(job_id)
        if job is None:
            raise HTTPException(404, "no such job")
        return job

    def view(job_id: str) -> dict:
        return _view(store, found(job_id))

    app.state.found = found
    return app


def _download_name(job, name: str) -> str:
    """clip.mp4 of "Last Snow" by "Ada" downloads as vinylverse-ada-last-snow.mp4."""
    words = " ".join(filter(None, (job.options.get("artist"), job.options.get("title"))))
    slug = re.sub(r"[^a-z0-9]+", "-", words.lower()).strip("-")[:60] or job.id
    stem, suffix = name.rsplit(".", 1)
    extra = "" if stem == "clip" else f"-{stem.replace('_', '-')}"
    return f"vinylverse-{slug}{extra}.{suffix}"


def _view(store: JobStore, job) -> dict:
    """A job as the API shows it: its record, plus the output files that exist so far."""
    data = job.as_dict()
    folder = store.folder(job.id)
    data["files"] = [name for name in OUTPUTS if (folder / name).is_file()]
    return data


def _options(title, artist, hint, scene, model, lyrics_source, start, end, tempo_scale, scale,
             segment="auto", sound_start=None) -> dict:
    def bad(msg):
        raise HTTPException(400, msg)

    if segment not in SEGMENT_MODES:
        bad(f"segment must be one of {', '.join(SEGMENT_MODES)}")
    if sound_start not in (None, ""):
        try:
            sound_start = parse_clock(sound_start)
        except ValueError as exc:
            bad(f"sound_start: {exc}")
    else:
        sound_start = None

    for name, value, limit in (("title", title, 120), ("artist", artist, 120), ("hint", hint, 200),
                               ("model", model, 120)):
        if len(value) > limit:
            bad(f"{name} is longer than {limit} characters")
    if scene != "director":
        if not scene.startswith("example:") or scene.split(":", 1)[1] not in examples():
            bad(f'scene must be "director" or one of ' + ", ".join(f'"example:{e}"' for e in examples()))
    if model and ":" not in model:
        bad("model must look like provider:model")
    if lyrics_source not in LYRICS_SOURCES:
        bad(f"lyrics_source must be one of {', '.join(LYRICS_SOURCES)}")
    if tempo_scale not in (0.5, 1, 2):
        bad("tempo_scale must be 0.5, 1 or 2")
    if not 0.1 <= scale <= 1.0:
        bad("scale must be between 0.1 and 1")
    if start is not None and end is not None and end <= start:
        bad("end must be after start")
    return {"title": title.strip(), "artist": artist.strip(), "hint": hint.strip(), "scene": scene,
            "model": model.strip(), "lyrics_source": lyrics_source, "start": start, "end": end,
            "tempo_scale": tempo_scale, "scale": scale, "segment": segment, "sound_start": sound_start}


async def _save_upload(upload: UploadFile, target: Path, limit: int) -> None:
    size = 0
    with target.open("wb") as f:
        while chunk := await upload.read(CHUNK):
            size += len(chunk)
            if size > limit:
                raise HTTPException(413, f"the file is larger than {limit // CHUNK} MB")
            f.write(chunk)
