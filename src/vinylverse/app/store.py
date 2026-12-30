"""Jobs and where they live.

A job is one request: a song in, a clip out. Its state lives in a SQLite
database (one file, safe for the API and several workers at once); its
files live in data/jobs/<id>/. SQLite keeps a personal or small setup to
one folder; the store is the only place that knows, so a server database
can replace it later without touching the rest.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

STATUSES = ("queued", "running", "done", "failed")


@dataclass
class Job:
    id: str
    status: str = "queued"
    stage: str = ""  # what it's doing now: analyse, lyrics, direct, render, done
    progress: float = 0.0  # 0..1 over the whole job
    message: str = ""
    error: str = ""
    options: dict = field(default_factory=dict)
    parent: str | None = None  # the job this one regenerates or tweaks
    created: float = 0.0
    updated: float = 0.0
    finished: float | None = None

    def as_dict(self) -> dict:
        return asdict(self)


class JobStore:
    def __init__(self, data_dir: str | Path):
        self.root = Path(data_dir)
        (self.root / "jobs").mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.root / "jobs.sqlite", check_same_thread=False, timeout=30,
                                   isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("""CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY, status TEXT NOT NULL, stage TEXT, progress REAL, message TEXT, error TEXT,
            options TEXT, parent TEXT, created REAL, updated REAL, finished REAL)""")
        self._db.execute("CREATE INDEX IF NOT EXISTS jobs_created ON jobs(created)")

    def folder(self, job_id: str) -> Path:
        if not job_id.isalnum():
            raise ValueError("bad job id")
        return self.root / "jobs" / job_id

    def create(self, options: dict, parent: str | None = None) -> Job:
        now = time.time()
        job = Job(uuid.uuid4().hex[:12], options=dict(options), parent=parent, created=now, updated=now)
        self.folder(job.id).mkdir(parents=True)
        with self._lock:
            self._db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?)", self._row(job))
        return job

    def get(self, job_id: str) -> Job | None:
        if not job_id.isalnum():
            return None
        with self._lock:
            row = self._db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return self._job(row) if row else None

    def list(self, limit: int = 50) -> list[Job]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM jobs ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
        return [self._job(r) for r in rows]

    def count(self, status: str) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM jobs WHERE status=?", (status,)).fetchone()[0]

    def update(self, job_id: str, **fields) -> Job:
        unknown = set(fields) - {"status", "stage", "progress", "message", "error", "options", "finished"}
        if unknown:
            raise ValueError(f"can't update {', '.join(sorted(unknown))}")
        if "status" in fields and fields["status"] not in STATUSES:
            raise ValueError(f"bad status {fields['status']}")
        if "options" in fields:
            fields["options"] = json.dumps(fields["options"])
        fields["updated"] = time.time()
        sets = ", ".join(f"{k}=?" for k in fields)
        with self._lock:
            self._db.execute(f"UPDATE jobs SET {sets} WHERE id=?", (*fields.values(), job_id))
        job = self.get(job_id)
        if job is None:
            raise KeyError(job_id)
        return job

    def delete(self, job_id: str) -> None:
        shutil.rmtree(self.folder(job_id), ignore_errors=True)
        with self._lock:
            self._db.execute("DELETE FROM jobs WHERE id=?", (job_id,))

    def older_than(self, seconds: float) -> list[Job]:
        cutoff = time.time() - seconds
        with self._lock:
            rows = self._db.execute("SELECT * FROM jobs WHERE created < ? AND status IN ('done','failed')",
                                    (cutoff,)).fetchall()
        return [self._job(r) for r in rows]

    @staticmethod
    def _row(job: Job) -> tuple:
        return (job.id, job.status, job.stage, job.progress, job.message, job.error, json.dumps(job.options),
                job.parent, job.created, job.updated, job.finished)

    @staticmethod
    def _job(row) -> Job:
        jid, status, stage, progress, message, error, options, parent, created, updated, finished = row
        return Job(jid, status, stage or "", progress or 0.0, message or "", error or "",
                   json.loads(options or "{}"), parent, created, updated, finished)
