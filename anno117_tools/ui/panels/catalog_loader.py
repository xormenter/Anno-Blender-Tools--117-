"""CatalogLoader: loads the game catalogs on one background thread, cancellable between catalogs."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from concurrent.futures import CancelledError, Executor, Future, wait
from typing import Any


class CatalogLoader:
    """Owns the executor and the pending futures; a worker of ``SessionState.workers``.

    Only :meth:`submit` and :meth:`take_done` are used while running, both on the main thread. The loader functions
    run on the executor and must not touch ``bpy``.
    """

    survives_load = False

    def __init__(self, executor: Executor) -> None:
        self._executor = executor
        self._cancel = threading.Event()
        self._pending: list[tuple[str, int, Future[Any]]] = []
        self._threads: set[threading.Thread] = set()

    @property
    def active(self) -> bool:
        """Whether a load has not been taken yet."""
        return bool(self._pending)

    def submit(self, tasks: Mapping[str, Callable[[], Any]], generation: int) -> None:
        """Queue one load per entry of ``tasks``, tagged with ``generation``."""
        cancel = self._cancel
        threads = self._threads
        for name, task in tasks.items():

            def run(task: Callable[[], Any] = task) -> Any:
                threads.add(threading.current_thread())
                if cancel.is_set():
                    raise CancelledError
                return task()

            self._pending.append((name, generation, self._executor.submit(run)))

    def take_done(self) -> list[tuple[str, int, Future[Any]]]:
        """Remove and return the finished loads as ``(name, generation, future)``."""
        done = [item for item in self._pending if item[2].done()]
        self._pending = [item for item in self._pending if item not in done]
        return done

    def wait(self) -> None:
        """Block until every queued load finished (background mode)."""
        wait([item[2] for item in self._pending])

    def cancel_pending(self) -> None:
        """Drop the queued loads; a running one finishes and its result is ignored. The loader stays usable."""
        self._cancel.set()
        self._cancel = threading.Event()
        for _name, _generation, future in self._pending:
            future.cancel()
        self._pending = []

    def cancel(self) -> None:
        """Drop everything and shut the executor down."""
        self.cancel_pending()
        self._executor.shutdown(wait=False, cancel_futures=True)

    def join(self, timeout: float) -> bool:
        """Wait for the executor's threads after :meth:`cancel`; True once none is alive."""
        end = time.monotonic() + timeout
        threads = list(self._threads)  # ThreadPoolExecutor offers no timed join; threads that ran a task are tracked
        for thread in threads:
            thread.join(max(0.0, end - time.monotonic()))
        return not any(thread.is_alive() for thread in threads)
