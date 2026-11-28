"""Export pipeline steps. ``bounds_step`` (T33) and ``texture_step`` (T31) replace their stub bodies later."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ....core.domain.data_path import DataPath


@dataclass(slots=True)
class PlannedFile:
    """A file the export will write below the target root."""

    data_path: DataPath
    data: bytes
    on_written: Callable[[], None] | None = None  # called after the file is on disk (or was already identical)
