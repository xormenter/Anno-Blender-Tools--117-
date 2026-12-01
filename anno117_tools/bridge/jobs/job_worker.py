"""JobWorker: a queued or running job as a worker the add-on can show and stop."""

from __future__ import annotations

from collections.abc import Callable

from .job import Job


class JobWorker:
    """Registered by ``start_job`` until the job finished. ``detach`` drops the completion callback."""

    survives_load = False

    def __init__(self, job: Job, detach: Callable[[], None]) -> None:
        self.job = job
        self._detach = detach

    @property
    def active(self) -> bool:
        """Whether the job has not finished."""
        return not self.job.done

    def cancel(self) -> None:
        """Cancel the job (runs its cleanup, which stops its processes)."""
        self.job.cancel()

    def join(self, timeout: float) -> bool:
        """Only called when the add-on shuts down: the callback must not run into torn-down modules."""
        self._detach()
        return self.job.done
