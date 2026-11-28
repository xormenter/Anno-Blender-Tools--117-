"""WorkerPool: thread pool for IO and decoding (numpy and file reads release the GIL)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from types import TracebackType
from typing import Any, TypeVar

T = TypeVar("T")
R = TypeVar("R")


class WorkerPool:
    """Thin wrapper around ``ThreadPoolExecutor`` with a cancel-friendly shutdown."""

    def __init__(self, workers: int) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max(1, workers), thread_name_prefix="anno")

    def submit(self, fn: Callable[..., T], *args: Any) -> Future[T]:
        """Run ``fn(*args)`` on a worker thread."""
        return self._executor.submit(fn, *args)

    def map(self, fn: Callable[[R], T], items: Iterable[R]) -> list[Future[T]]:
        """Submit ``fn(item)`` for every item; the futures keep the item order."""
        return [self._executor.submit(fn, item) for item in items]

    def shutdown(self, *, wait: bool = False, cancel_pending: bool = True) -> None:
        """Stop the pool; queued work is dropped when ``cancel_pending``."""
        self._executor.shutdown(wait=wait, cancel_futures=cancel_pending)

    def __enter__(self) -> WorkerPool:
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.shutdown(wait=True, cancel_pending=exc_type is not None)
