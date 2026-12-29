"""Keeping the data folder in check: old jobs are removed, and jobs lost to a restart are marked failed."""

from __future__ import annotations

import threading
import time

from .store import JobStore

DAY = 24 * 3600


def remove_old_jobs(store: JobStore, keep_days: float) -> int:
    """Delete finished jobs (and their files) older than keep_days. Returns how many went."""
    if keep_days <= 0:
        return 0
    old = store.older_than(keep_days * DAY)
    for job in old:
        store.delete(job.id)
    return len(old)


def fail_orphans(store: JobStore) -> int:
    """With the local queue, jobs that were waiting or running when the API stopped will never run."""
    lost = [job for job in store.list(10_000) if job.status in ("queued", "running")]
    for job in lost:
        store.update(job.id, status="failed", error="the server restarted before this job finished; try again",
                     finished=time.time())
    return len(lost)


class Janitor:
    """Removes old jobs once an hour, in the background."""

    def __init__(self, store: JobStore, keep_days: float, every: float = 3600):
        self.store, self.keep_days, self.every = store, keep_days, every
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="vinylverse-janitor", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while True:
            remove_old_jobs(self.store, self.keep_days)
            if self._stop.wait(self.every):
                return
