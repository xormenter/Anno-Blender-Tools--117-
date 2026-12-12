"""FileSource over a folder on disk (the game folder or a mod folder)."""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator
from pathlib import Path

from ..domain.data_path import DataPath
from ..errors import MissingFileError, ReadError
from .file_source import FileStat

log = logging.getLogger(__name__)

_IS_WINDOWS: bool = os.name == "nt"


class DirectorySource:
    """Read-only access to files below `root`. Lookup is case-insensitive.

    On Windows the OS resolves case. On other systems each path segment that does not match
    exactly is resolved against a lowercase listing of its directory (cached per instance).
    """

    def __init__(self, root: Path, name: str) -> None:
        """Create a source rooted at `root`; `name` identifies it in logs and errors."""
        self.root: Path = root
        self.name: str = name
        self._listings: dict[str, dict[str, str]] = {}

    def _listing(self, directory: Path) -> dict[str, str]:
        key = str(directory)
        cached = self._listings.get(key)
        if cached is not None:
            return cached
        table: dict[str, str] = {}
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    table[entry.name.lower()] = entry.name
        except OSError as exc:
            log.warning("cannot list directory %s: %s", directory, exc)
        self._listings[key] = table
        return table

    def _resolve(self, path: DataPath) -> Path | None:
        parts = [part for part in path.text.split("/") if part]
        if not parts or any(part == ".." or ":" in part for part in parts):
            return None
        direct = self.root.joinpath(*parts)
        if direct.exists():
            return direct
        if _IS_WINDOWS:
            return None
        current = self.root
        for part in parts:
            actual = self._listing(current).get(part.lower())
            if actual is None:
                return None
            current = current / actual
        return current if current.exists() else None

    def _require(self, path: DataPath) -> Path:
        target = self._resolve(path)
        if target is None or not target.is_file():
            raise MissingFileError(f"file not found in source '{self.name}'", path=path.text)
        return target

    def exists(self, path: DataPath) -> bool:
        """Return True when `path` is a file in this source."""
        target = self._resolve(path)
        return target is not None and target.is_file()

    def read(self, path: DataPath) -> bytes:
        """Return the bytes of `path`. Raises MissingFileError or ReadError."""
        target = self._require(path)
        try:
            return target.read_bytes()
        except OSError as exc:
            raise ReadError(f"cannot read file: {exc}", path=path.text) from exc

    def stat(self, path: DataPath) -> FileStat:
        """Return size and modification time of `path`. Raises MissingFileError or ReadError."""
        target = self._require(path)
        try:
            info = target.stat()
        except OSError as exc:
            raise ReadError(f"cannot stat file: {exc}", path=path.text) from exc
        return FileStat(size=info.st_size, mtime_ns=info.st_mtime_ns)

    def iter_files(self, prefix: DataPath | None = None, suffix: str = "") -> Iterator[DataPath]:
        """Yield every file below `prefix` (default: whole root) whose name ends with `suffix` (case-insensitive).

        Yielded paths are relative to the root. Symbolic links to folders are not followed.
        """
        for path, _ in self.iter_files_with_stat(prefix, suffix):
            yield path

    def iter_files_with_stat(
        self, prefix: DataPath | None = None, suffix: str = ""
    ) -> Iterator[tuple[DataPath, FileStat]]:
        """Like `iter_files` but also yields each file's stat (from the directory scan)."""
        if prefix is None or not prefix.text:
            start: Path | None = self.root
            start_rel = ""
        else:
            start = self._resolve(prefix)
            start_rel = prefix.text
        if start is None or not start.is_dir():
            return
        wanted = suffix.lower()
        stack: list[tuple[Path, str]] = [(start, start_rel)]
        while stack:
            directory, rel = stack.pop()
            try:
                with os.scandir(directory) as iterator:
                    entries = sorted(iterator, key=lambda entry: entry.name)
            except OSError as exc:
                log.warning("cannot list directory %s: %s", directory, exc)
                continue
            for entry in entries:
                child_rel = f"{rel}/{entry.name}" if rel else entry.name
                if entry.is_dir(follow_symlinks=False):
                    stack.append((Path(entry.path), child_rel))
                elif entry.name.lower().endswith(wanted) and entry.is_file():
                    try:
                        info = entry.stat()
                    except OSError as exc:
                        log.warning("cannot stat %s: %s", entry.path, exc)
                        continue
                    yield DataPath.of(child_rel), FileStat(size=info.st_size, mtime_ns=info.st_mtime_ns)

    def real_path(self, path: DataPath) -> Path:
        """Return the resolved absolute disk path of `path`. Raises MissingFileError."""
        return self._require(path).resolve()
