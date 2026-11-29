"""Ordered stack of FileSources: the first source that has a path wins."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path

from ..domain.data_path import DataPath
from ..errors import MissingFileError
from .file_source import FileSource, FileStat


class LayeredFileSystem:
    """Combines several sources, e.g. `[mod folder, game folder]`. Implements the FileSource protocol."""

    name: str = "layered"

    def __init__(self, sources: Sequence[FileSource]) -> None:
        """Create the stack; earlier sources override later ones."""
        self._sources: tuple[FileSource, ...] = tuple(sources)

    @property
    def sources(self) -> tuple[FileSource, ...]:
        """The layers in lookup order."""
        return self._sources

    def which(self, path: DataPath) -> FileSource | None:
        """Return the first source that has `path`, or None."""
        for source in self._sources:
            if source.exists(path):
                return source
        return None

    def _require(self, path: DataPath) -> FileSource:
        source = self.which(path)
        if source is None:
            raise MissingFileError("file not found in any source", path=path.text)
        return source

    def exists(self, path: DataPath) -> bool:
        """Return True when any layer has `path`."""
        return self.which(path) is not None

    def read(self, path: DataPath) -> bytes:
        """Read `path` from the first layer that has it. Raises MissingFileError."""
        return self._require(path).read(path)

    def read_with_source(self, path: DataPath) -> tuple[bytes, FileSource]:
        """Read `path` and return the layer it came from, with one lookup per layer. Raises MissingFileError."""
        for source in self._sources:
            try:
                return source.read(path), source
            except MissingFileError:
                continue
        raise MissingFileError("file not found in any source", path=path.text)

    def stat(self, path: DataPath) -> FileStat:
        """Stat `path` in the first layer that has it. Raises MissingFileError."""
        return self._require(path).stat(path)

    def iter_files(self, prefix: DataPath | None = None, suffix: str = "") -> Iterator[DataPath]:
        """Yield each matching path once; a path shadowed by an earlier layer is skipped."""
        seen: set[str] = set()
        for source in self._sources:
            for path in source.iter_files(prefix, suffix):
                if path.key in seen:
                    continue
                seen.add(path.key)
                yield path

    def iter_files_with_stat(
        self, prefix: DataPath | None = None, suffix: str = ""
    ) -> Iterator[tuple[DataPath, FileStat]]:
        """Like `iter_files` but also yields the stat of the winning layer's file, without per-file lookups."""
        seen: set[str] = set()
        for source in self._sources:
            for path, info in source.iter_files_with_stat(prefix, suffix):
                if path.key in seen:
                    continue
                seen.add(path.key)
                yield path, info

    def real_path(self, path: DataPath) -> Path | None:
        """Disk location of `path` in the layer that provides it; None for memory layers."""
        return self._require(path).real_path(path)
