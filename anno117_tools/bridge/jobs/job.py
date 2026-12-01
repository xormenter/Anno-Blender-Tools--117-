"""Job: a cancellable generator wrapped for step-wise (modal) or blocking execution."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Generator
from dataclasses import dataclass, field
from typing import Any

from ...core.errors import AnnoError
from ..error_log import report_error

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Progress:
    """What a job reports between steps."""

    phase: str
    fraction: float = 0.0
    message: str = ""
    done_count: int = 0  # items finished successfully
    total: int = 0  # items to do; 0 when the job does not count


class JobCancelledError(AnnoError):
    """Raised by ``run_blocking`` when the job was cancelled."""


class CancelToken:
    """Thread-safe cancel flag handed to the job generator."""

    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        """Request cancellation."""
        self._event.set()

    @property
    def cancelled(self) -> bool:
        """True once cancellation was requested."""
        return self._event.is_set()


@dataclass(slots=True)
class PhaseTimings:
    """Wall-clock seconds per phase; ``mark`` closes the previous phase and opens the next."""

    seconds: dict[str, float] = field(default_factory=dict)
    _current: str | None = None
    _started: float = 0.0

    def mark(self, phase: str | None) -> None:
        """Close the running phase and start ``phase`` (None only closes)."""
        now = time.perf_counter()
        if self._current is not None:
            self.seconds[self._current] = self.seconds.get(self._current, 0.0) + now - self._started
        self._current = phase
        self._started = now

    def table(self, title: str) -> str:
        """Multi-line text table of the phases and the total."""
        total = sum(self.seconds.values())
        lines = [f"{title}: phase timings"]
        lines += [f"  {name:<14}{value * 1000:10.1f} ms" for name, value in self.seconds.items()]
        lines.append(f"  {'total':<14}{total * 1000:10.1f} ms")
        return "\n".join(lines)


JobGenerator = Generator[Progress, None, Any]


class Job:
    """A unit of work driven by ``step()``. The generator yields ``Progress`` and returns the result.

    ``cleanup`` runs when the job is cancelled or fails (removes half-built data). Anything escaping the generator
    is logged and stored in ``error``; ``step`` itself never raises.
    """

    def __init__(
        self,
        name: str,
        factory: Callable[[CancelToken], JobGenerator],
        cleanup: Callable[[], None] | None = None,
        group: str = "",
    ) -> None:
        self.name = name
        self.group = group  # jobs of one feature, e.g. "library"
        self.token = CancelToken()
        self.result: Any = None
        self.error: Exception | None = None
        self.cancelled = False
        self.done = False
        self.progress = Progress("start")
        self._cleanup = cleanup
        self._gen: JobGenerator | None = factory(self.token)

    def step(self) -> Progress | None:
        """Advance to the next yield. Returns the progress, or None when the job finished (done is then True)."""
        if self.done:
            return None
        if self.token.cancelled:
            self.cancel()
            return None
        assert self._gen is not None
        try:
            self.progress = next(self._gen)
            return self.progress
        except StopIteration as stop:
            self.result = stop.value
            self._finish()
        except Exception as exc:
            report_error(f"job {self.name} failed", logger=log)
            self.error = exc
            self._finish()
            self._run_cleanup()
        return None

    def cancel(self) -> None:
        """Cancel: stop the generator, run the cleanup. Safe to call repeatedly or after the job finished."""
        self.token.cancel()
        if self.done:
            return
        self.cancelled = True
        if self._gen is not None:
            try:
                self._gen.close()
            except Exception:
                report_error(f"job {self.name} raised while closing", logger=log)
        self._finish()
        self._run_cleanup()

    def _finish(self) -> None:
        self.done = True
        self._gen = None

    def _run_cleanup(self) -> None:
        if self._cleanup is None:
            return
        try:
            self._cleanup()
        except Exception:
            report_error(f"cleanup of job {self.name} failed", logger=log)
