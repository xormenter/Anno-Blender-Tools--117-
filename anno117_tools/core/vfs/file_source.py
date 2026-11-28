from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from ..domain.data_path import DataPath


@dataclass(frozen=True, slots=True)
class FileStat:
    size: int
    mtime_ns: int


class FileSource(Protocol):
    """Read access to one root (game folder, mod folder, memory). Paths are DataPaths."""

    name: str

    def exists(self, path: DataPath) -> bool: ...

    def read(self, path: DataPath) -> bytes: ...  # raises MissingFileError

    def stat(self, path: DataPath) -> FileStat: ...  # raises MissingFileError

    def iter_files(self, prefix: DataPath | None = None, suffix: str = "") -> Iterator[DataPath]: ...

    def iter_files_with_stat(
        self, prefix: DataPath | None = None, suffix: str = ""
    ) -> Iterator[tuple[DataPath, FileStat]]: ...

    def real_path(self, path: DataPath) -> Path | None: ...  # None for non-disk sources
