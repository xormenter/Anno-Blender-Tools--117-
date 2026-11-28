"""In-memory FileSource, mainly for tests and synthetic fixtures."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from ..domain.data_path import DataPath
from ..errors import MissingFileError
from .file_source import FileStat


class MemorySource:
    """FileSource over a dict of path -> bytes. Keys are normalised with `DataPath.of`."""

    def __init__(self, files: dict[str, bytes], name: str = "memory") -> None:
        """Create a source holding a copy of `files`."""
        self.name: str = name
        self._files: dict[str, tuple[DataPath, bytes]] = {}
        for raw_path, data in files.items():
            self.write(DataPath.of(raw_path), data)

    def write(self, path: DataPath, data: bytes) -> None:
        """Store `data` under `path`, replacing any existing content."""
        self._files[path.key] = (path, bytes(data))

    def exists(self, path: DataPath) -> bool:
        """Return True when `path` is stored in this source."""
        return path.key in self._files

    def read(self, path: DataPath) -> bytes:
        """Return the bytes stored under `path`. Raises MissingFileError."""
        return self._entry(path)[1]

    def stat(self, path: DataPath) -> FileStat:
        """Return the size of `path`; mtime is always 0 for memory files. Raises MissingFileError."""
        return FileStat(size=len(self._entry(path)[1]), mtime_ns=0)

    def iter_files(self, prefix: DataPath | None = None, suffix: str = "") -> Iterator[DataPath]:
        """Yield stored paths below `prefix` whose name ends with `suffix`, sorted by key."""
        wanted = suffix.lower()
        base = f"{prefix.key}/" if prefix is not None and prefix.text else ""
        for key in sorted(self._files):
            path, _ = self._files[key]
            if key.startswith(base) and key.endswith(wanted):
                yield path

    def iter_files_with_stat(
        self, prefix: DataPath | None = None, suffix: str = ""
    ) -> Iterator[tuple[DataPath, FileStat]]:
        """Like `iter_files` but also yields each file's stat."""
        for path in self.iter_files(prefix, suffix):
            yield path, self.stat(path)

    def real_path(self, path: DataPath) -> Path | None:
        """Memory files have no disk location; always None (after checking existence)."""
        self._entry(path)
        return None

    def _entry(self, path: DataPath) -> tuple[DataPath, bytes]:
        entry = self._files.get(path.key)
        if entry is None:
            raise MissingFileError(f"file not found in source '{self.name}'", path=path.text)
        return entry
