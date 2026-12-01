"""ErrorEntry: one failure shown by the error counter."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ErrorEntry:
    """When something failed (epoch seconds), what was being done and the short reason."""

    time: float
    context: str
    message: str
