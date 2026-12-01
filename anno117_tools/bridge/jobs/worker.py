"""Worker: anything running beside the UI that the add-on must be able to stop."""

from __future__ import annotations

from typing import Protocol


class Worker(Protocol):
    """Registered in ``SessionState.workers`` while it may be running."""

    @property
    def active(self) -> bool:
        """Whether it is still running."""

    def cancel(self) -> None:
        """Ask it to stop. Safe to call repeatedly."""

    def join(self, timeout: float) -> bool:
        """Wait up to ``timeout`` seconds; True once it has stopped."""
