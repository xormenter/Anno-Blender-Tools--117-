"""The running library workers: build jobs and preview processes."""

from __future__ import annotations

from ..jobs.job_worker import JobWorker
from ..jobs.worker import Worker
from ..session_state import get_session
from .library_build_service import GROUP, PREVIEW_WORKER


def library_workers() -> list[Worker]:
    """The active workers of the library."""
    return [
        worker
        for name, worker in get_session().workers.items()
        if worker.active
        and (name.startswith(PREVIEW_WORKER) or (isinstance(worker, JobWorker) and worker.job.group == GROUP))
    ]


def build_progress() -> tuple[int, int, int]:
    """``(built, total, finished entries)`` summed over the running build jobs."""
    steps = [w.job.progress for w in library_workers() if isinstance(w, JobWorker)]
    total = sum(p.total for p in steps)
    return sum(p.done_count for p in steps), total, sum(round(p.fraction * p.total) for p in steps)
