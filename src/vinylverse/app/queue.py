"""Where jobs wait for a worker.

redis   RQ on Redis: separate worker processes (`vinylverse worker`), as many
        as the machine can take, and jobs survive an API restart.
local   a thread inside the API process, for trying the app on one machine
        without Redis. Jobs queued when the API stops are not picked up again.

Chosen with VINYLVERSE_QUEUE (default: redis if VINYLVERSE_REDIS_URL is set,
else local).
"""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Protocol

from .pipeline import run_job
from .store import JobStore

QUEUE_NAME = "vinylverse"
JOB_TIMEOUT = 30 * 60  # seconds: long songs at full size with a slow model still fit


class Queue(Protocol):
    kind: str

    def submit(self, job_id: str) -> None: ...

    def waiting(self) -> int: ...


def work(data_dir: str, job_id: str) -> None:
    """What a worker runs for one job (RQ imports this by name)."""
    run_job(JobStore(data_dir), job_id)


class LocalQueue:
    kind = "local"

    def __init__(self, store: JobStore, workers: int = 1):
        self.store = store
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="vinylverse-job")

    def submit(self, job_id: str) -> None:
        self._pool.submit(run_job, self.store, job_id)

    def waiting(self) -> int:
        return self.store.count("queued")

    def shutdown(self, wait: bool = True) -> None:
        self._pool.shutdown(wait=wait)


class RedisQueue:
    kind = "redis"

    def __init__(self, store: JobStore, url: str):
        try:
            from redis import Redis
            from rq import Queue as RQ
        except ImportError:
            raise RuntimeError('the redis queue needs the app extra: pip install "vinylverse[app]"') from None
        self.store = store
        self.redis = Redis.from_url(url)
        self.rq = RQ(QUEUE_NAME, connection=self.redis)

    def submit(self, job_id: str) -> None:
        self.rq.enqueue(work, str(self.store.root), job_id, job_id=f"vv-{job_id}", job_timeout=JOB_TIMEOUT,
                        result_ttl=3600, failure_ttl=24 * 3600)

    def waiting(self) -> int:
        return len(self.rq)


def make_queue(store: JobStore, kind: str | None = None, url: str | None = None) -> Queue:
    url = url or os.environ.get("VINYLVERSE_REDIS_URL", "")
    kind = kind or os.environ.get("VINYLVERSE_QUEUE") or ("redis" if url else "local")
    if kind == "local":
        return LocalQueue(store)
    if kind == "redis":
        if not url:
            raise RuntimeError("set VINYLVERSE_REDIS_URL (e.g. redis://localhost:6379/0) for the redis queue")
        return RedisQueue(store, url)
    raise RuntimeError(f"unknown queue '{kind}'; use local or redis")


def run_worker(data_dir: str | Path, url: str | None = None, burst: bool = False) -> None:
    """Process jobs from Redis until stopped (or until the queue is empty, with burst)."""
    from redis import Redis
    from rq import Worker

    url = url or os.environ.get("VINYLVERSE_REDIS_URL", "redis://localhost:6379/0")
    JobStore(data_dir)  # make sure the folder and database exist before the first job
    Worker([QUEUE_NAME], connection=Redis.from_url(url)).work(burst=burst)
