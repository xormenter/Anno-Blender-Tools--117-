"""Cached snapshot of all file paths of a DirectorySource."""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Iterable
from pathlib import Path

from ..domain.data_path import DataPath
from .directory_source import DirectorySource

log = logging.getLogger(__name__)

_VERSION: int = 1


class FileIndex:
    """Immutable, sorted list of DataPaths with fast membership tests."""

    def __init__(self, paths: Iterable[DataPath]) -> None:
        """Create an index from `paths`; duplicates (case-insensitive) are dropped."""
        unique: dict[str, DataPath] = {}
        for path in paths:
            unique.setdefault(path.key, path)
        self._by_key: dict[str, DataPath] = unique

    @classmethod
    def load_or_build(cls, source: DirectorySource, cache_file: Path) -> FileIndex:
        """Load the index from `cache_file` if it still matches `source`, else walk the folder and save it.

        The cache is keyed by the root path and the mtimes of `root/data` and its direct child folders.
        A corrupt or unwritable cache file is logged and ignored (the index is still returned).
        """
        fingerprint = _fingerprint(source)
        cached = _read_cache(cache_file, fingerprint)
        if cached is not None:
            log.info("loaded file index of %s from cache: %d files", source.name, len(cached))
            return cls(cached)
        started = time.perf_counter()
        index = cls(source.iter_files())
        log.info("built file index of %s: %d files in %.2fs", source.name, index.count, time.perf_counter() - started)
        _write_cache(cache_file, fingerprint, index.paths())
        return index

    def paths(self, suffix: str = "") -> list[DataPath]:
        """All paths sorted by key, optionally only those ending with `suffix` (case-insensitive)."""
        wanted = suffix.lower()
        return [path for key, path in sorted(self._by_key.items()) if key.endswith(wanted)]

    def __contains__(self, item: object) -> bool:
        """True when a DataPath (or path text) is in the index, case-insensitively."""
        if isinstance(item, DataPath):
            return item.key in self._by_key
        if isinstance(item, str):
            return DataPath.of(item).key in self._by_key
        return False

    @property
    def count(self) -> int:
        """Number of indexed files."""
        return len(self._by_key)


def _mtime(path: Path) -> int | None:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return None


def _fingerprint(source: DirectorySource) -> dict[str, object]:
    data_dir = source.root / "data"
    stamps: dict[str, int | None] = {"data": _mtime(data_dir)}
    if data_dir.is_dir():
        try:
            with os.scandir(data_dir) as entries:
                for entry in sorted(entries, key=lambda item: item.name):
                    if entry.is_dir(follow_symlinks=False):
                        stamps[f"data/{entry.name}"] = _mtime(Path(entry.path))
        except OSError as exc:
            log.warning("cannot list %s for the file index fingerprint: %s", data_dir, exc)
    return {"version": _VERSION, "root": str(source.root.resolve()), "stamps": stamps}


def _read_cache(cache_file: Path, fingerprint: dict[str, object]) -> list[DataPath] | None:
    if not cache_file.is_file():
        return None
    try:
        payload = json.loads(cache_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        log.warning("ignoring unreadable file index cache %s: %s", cache_file, exc)
        return None
    if not isinstance(payload, dict) or payload.get("fingerprint") != fingerprint:
        return None
    raw = payload.get("paths")
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        log.warning("ignoring malformed file index cache %s", cache_file)
        return None
    return [DataPath.of(item) for item in raw]


def _write_cache(cache_file: Path, fingerprint: dict[str, object], paths: list[DataPath]) -> None:
    payload = {"fingerprint": fingerprint, "paths": [path.text for path in paths]}
    temp = cache_file.with_name(cache_file.name + ".tmp")
    try:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        temp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        temp.replace(cache_file)
    except OSError as exc:
        log.warning("cannot write file index cache %s: %s", cache_file, exc)
