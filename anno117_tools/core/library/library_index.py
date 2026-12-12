"""SQLite index of every cfg: dependencies, cache keys and build status. Use from one thread."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from ..domain.data_path import DataPath
from ..errors import AnnoError
from ..infra.content_hash import hash_bytes
from ..vfs.file_source import FileStat
from ..vfs.layered_file_system import LayeredFileSystem
from .cache_key import CONVERTER_VERSION
from .dependency_scanner import Dependencies, scan_dependencies

log = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS entries(
  data_path TEXT PRIMARY KEY COLLATE NOCASE, source TEXT, size INT, mtime_ns INT,
  file_hash TEXT, cache_key TEXT, status TEXT, blend_path TEXT, preview_path TEXT,
  tags TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS deps(
  data_path TEXT COLLATE NOCASE, dep_path TEXT COLLATE NOCASE, kind TEXT);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
"""
_INDEXES = """
CREATE INDEX IF NOT EXISTS deps_by_path ON deps(data_path);
CREATE INDEX IF NOT EXISTS deps_by_dep ON deps(dep_path);
"""
_COLUMNS = "data_path, source, size, mtime_ns, file_hash, cache_key, status, blend_path, preview_path, tags, error"
_BATCH = 500
_READ_THREADS = 8


class EntryStatus(str, Enum):
    """Build status of a library entry."""

    NOT_BUILT = "NOT_BUILT"
    BUILT = "BUILT"
    STALE = "STALE"
    FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class LibraryEntry:
    """One row of the index."""

    data_path: DataPath
    source: str
    size: int
    mtime_ns: int
    file_hash: str
    cache_key: str
    status: EntryStatus
    blend_path: str
    preview_path: str
    tags: tuple[str, ...]
    error: str


@dataclass(frozen=True, slots=True)
class _Loaded:
    """One cfg read on a pool thread; ``deps`` is None when the content hash did not change."""

    fhash: str
    source: str
    deps: Dependencies | None


@dataclass(frozen=True, slots=True)
class RefreshStats:
    """Counts from one `LibraryIndex.refresh`."""

    added: int = 0
    changed: int = 0
    removed: int = 0
    unchanged: int = 0
    stale_dependants: int = 0
    failed_reads: int = 0


def _tags_for(data_path: DataPath) -> tuple[str, ...]:
    parts = data_path.key.split("/")[:-1]
    if "graphics" in parts:
        return tuple(parts[parts.index("graphics") + 1 :])
    return tuple(parts)


def _row_to_entry(row: tuple[object, ...]) -> LibraryEntry:
    path, source, size, mtime, fhash, ckey, status, blend, preview, tags, error = row
    return LibraryEntry(
        data_path=DataPath(str(path)),
        source=str(source or ""),
        size=int(str(size or 0)),
        mtime_ns=int(str(mtime or 0)),
        file_hash=str(fhash or ""),
        cache_key=str(ckey or ""),
        status=EntryStatus(str(status)),
        blend_path=str(blend or ""),
        preview_path=str(preview or ""),
        tags=tuple(str(tags or "").split()),
        error=str(error or ""),
    )


def bulk_stats(fs: LayeredFileSystem, suffix: str = ".cfg") -> tuple[list[DataPath], dict[str, FileStat]]:
    """List files with `suffix` and their stats in one directory scan (fast path for `refresh`)."""
    paths: list[DataPath] = []
    stats: dict[str, FileStat] = {}
    for path, info in fs.iter_files_with_stat(None, suffix):
        paths.append(path)
        stats[path.key] = info
    return paths, stats


def _like_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _quick_check(db: sqlite3.Connection) -> str:
    try:
        row = db.execute("PRAGMA quick_check(1)").fetchone()
    except sqlite3.DatabaseError as exc:
        return str(exc)
    return str(row[0]) if row else "no result"


def _open_healthy(db_path: Path) -> sqlite3.Connection:
    """Connect to ``db_path``; a damaged file is moved aside (``.corrupt``) and a fresh index started.

    The index only caches what the game files and built blends already hold, so starting over loses nothing but time.
    """
    db = sqlite3.connect(str(db_path))
    if str(db_path) == ":memory:" or not db_path.is_file():
        return db
    problem = _quick_check(db)
    if problem == "ok":
        return db
    db.close()
    aside = db_path.with_name(db_path.name + ".corrupt")
    log.warning("library index %s is damaged (%s); moved to %s and rebuilding", db_path, problem[:200], aside)
    for suffix in ("-journal", "-wal", "-shm"):
        db_path.with_name(db_path.name + suffix).unlink(missing_ok=True)
    db_path.replace(aside)
    return sqlite3.connect(str(db_path))


class LibraryIndex:
    """Index database. One connection per instance: use from a single thread only."""

    def __init__(self, db_path: Path) -> None:
        if str(db_path) != ":memory:":
            db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db = _open_healthy(db_path)
        self._db.executescript(_SCHEMA)
        self._db.executescript(_INDEXES)
        self._db.execute("PRAGMA synchronous=NORMAL")
        stored = self.get_meta("converter_version")
        if stored is not None and stored != CONVERTER_VERSION:
            log.info("converter version %s -> %s: marking built entries stale", stored, CONVERTER_VERSION)
            self._db.execute(
                "UPDATE entries SET status=? WHERE status IN (?,?)",
                (EntryStatus.STALE.value, EntryStatus.BUILT.value, EntryStatus.FAILED.value),
            )
        self.set_meta("converter_version", CONVERTER_VERSION)

    def close(self) -> None:
        """Commit and close the connection."""
        self._db.commit()
        self._db.close()

    def get_meta(self, key: str) -> str | None:
        """Value from the meta table."""
        row = self._db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return None if row is None else str(row[0])

    def set_meta(self, key: str, value: str) -> None:
        """Store a meta value (e.g. game fingerprint)."""
        self._db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (key, value))
        self._db.commit()

    # ---- refresh -------------------------------------------------------------------------
    def refresh(
        self,
        fs: LayeredFileSystem,
        file_paths: Iterable[DataPath],
        stats: Mapping[str, FileStat] | None = None,
        *,
        prune: bool = True,
    ) -> RefreshStats:
        """Sync the index with `file_paths`: add new, detect changed (stat, then hash), drop vanished.

        `stats` maps DataPath keys to precomputed stats (see `bulk_stats`); missing keys fall back to `fs.stat`.
        With ``prune=False`` rows missing from `file_paths` are kept (a partial refresh, see `index_closure`).
        """
        db = self._db
        existing = {
            str(r[0]).lower(): (int(r[1] or 0), int(r[2] or 0), str(r[3] or ""))
            for r in db.execute("SELECT data_path, size, mtime_ns, file_hash FROM entries")
        }
        bulk = not existing
        if bulk:  # first fill: build the dependency indexes after the rows are in
            db.execute("DROP INDEX IF EXISTS deps_by_path")
            db.execute("DROP INDEX IF EXISTS deps_by_dep")
        seen: set[str] = set()
        added = changed = unchanged = failed = 0
        changed_paths: list[str] = []
        todo: list[tuple[DataPath, FileStat, tuple[int, int, str] | None]] = []
        for path in file_paths:
            key = path.key
            if key in seen:
                continue
            seen.add(key)
            old = existing.get(key)
            try:
                st = stats.get(key) if stats is not None else None
                if st is None:
                    st = fs.stat(path)
            except (AnnoError, OSError):
                log.exception("cannot index %s", path)
                failed += 1
                continue
            if old is not None and old[0] == st.size and old[1] == st.mtime_ns:
                unchanged += 1
                continue
            todo.append((path, st, old))

        def load(item: tuple[DataPath, FileStat, tuple[int, int, str] | None]) -> _Loaded | None:
            path, _, old = item
            try:
                data, source = fs.read_with_source(path)
            except (AnnoError, OSError):
                log.exception("cannot index %s", path)
                return None
            try:
                fhash = hash_bytes(data)
                deps = None if old is not None and old[2] == fhash else scan_dependencies(data)
            except Exception:
                log.exception("cannot scan %s", path)
                return None
            return _Loaded(fhash, source.name, deps)

        new_entries: list[tuple[object, ...]] = []
        new_deps: list[tuple[str, str, str]] = []
        with ThreadPoolExecutor(max_workers=_READ_THREADS) as pool:
            for item, loaded in zip(todo, pool.map(load, todo, chunksize=64), strict=True):
                path, st, old = item
                if loaded is None:
                    failed += 1
                    continue
                if loaded.deps is None:
                    db.execute(
                        "UPDATE entries SET size=?, mtime_ns=?, source=? WHERE data_path=?",
                        (st.size, st.mtime_ns, loaded.source, path.text),
                    )
                    unchanged += 1
                    continue
                deps = loaded.deps
                rows = (
                    [(path.text, d, "cfg") for d in deps.sub_cfgs]
                    + [(path.text, d, "rdm") for d in deps.rdms]
                    + [(path.text, d, "texture") for d in deps.textures]
                )
                if old is None:
                    new_entries.append(
                        (
                            path.text,
                            loaded.source,
                            st.size,
                            st.mtime_ns,
                            loaded.fhash,
                            "",
                            EntryStatus.NOT_BUILT.value,
                            "",
                            "",
                            " ".join(_tags_for(path)),
                            "",
                        )
                    )
                    new_deps += rows
                    added += 1
                else:
                    db.execute("DELETE FROM deps WHERE data_path=?", (path.text,))
                    db.executemany("INSERT INTO deps VALUES(?,?,?)", rows)
                    db.execute(
                        "UPDATE entries SET size=?, mtime_ns=?, source=?, file_hash=?, status=?, error='' "
                        "WHERE data_path=?",
                        (st.size, st.mtime_ns, loaded.source, loaded.fhash, EntryStatus.STALE.value, path.text),
                    )
                    changed += 1
                    changed_paths.append(path.text)
        if new_entries:
            db.executemany(f"INSERT OR REPLACE INTO entries({_COLUMNS}) VALUES(?,?,?,?,?,?,?,?,?,?,?)", new_entries)
            db.executemany("INSERT INTO deps VALUES(?,?,?)", new_deps)
        if bulk:
            db.executescript(_INDEXES)
        vanished = [k for k in existing if k not in seen] if prune else []
        for start in range(0, len(vanished), _BATCH):
            chunk = vanished[start : start + _BATCH]
            marks = ",".join("?" * len(chunk))
            db.execute(f"DELETE FROM entries WHERE data_path IN ({marks})", chunk)
            db.execute(f"DELETE FROM deps WHERE data_path IN ({marks})", chunk)
        stale = self._propagate_stale(changed_paths)
        db.commit()
        return RefreshStats(added, changed, len(vanished), unchanged, stale, failed)

    def index_closure(self, fs: LayeredFileSystem, roots: Iterable[DataPath]) -> int:
        """Index ``roots`` and every sub-cfg they reference (transitively), reading only those files.

        Unbuilt cfgs nobody asked for need no row yet, and a cfg that was never indexed cannot be built or stale,
        so the dependency graph only has to cover what is reached. Returns the number of cfgs visited.
        """
        visited: set[str] = set()
        frontier = list(roots)
        while frontier:
            batch: list[DataPath] = []
            for path in frontier:
                if path.key not in visited:
                    visited.add(path.key)
                    if fs.exists(path):
                        batch.append(path)
            if not batch:
                break
            self.refresh(fs, batch, prune=False)
            frontier = [DataPath(dep) for path in batch for dep in self.dependencies(path, "cfg")]
        return len(visited)

    def _propagate_stale(self, roots: list[str]) -> int:
        """Mark every transitive dependant of `roots` STALE (only entries that were built or failed)."""
        db = self._db
        visited = {r.lower() for r in roots}
        queue = list(visited)
        marked = 0
        while queue:
            current = queue.pop()
            rows = db.execute(
                "SELECT d.data_path, e.status FROM deps d JOIN entries e ON e.data_path=d.data_path "
                "WHERE d.dep_path=? AND d.kind='cfg'",
                (current,),
            ).fetchall()
            for dependant, status in rows:
                key = str(dependant).lower()
                if key in visited:
                    continue
                visited.add(key)
                queue.append(key)
                if status in (EntryStatus.BUILT.value, EntryStatus.FAILED.value):
                    db.execute(
                        "UPDATE entries SET status=? WHERE data_path=?",
                        (EntryStatus.STALE.value, dependant),
                    )
                    marked += 1
        return marked

    # ---- build planning ------------------------------------------------------------------
    def entries_to_build(self, roots: Iterable[DataPath]) -> list[DataPath]:
        """Unbuilt/stale roots plus their unbuilt/stale sub-cfg dependencies, dependencies first.

        Cycles are broken with a warning (the back edge is ignored).
        """
        status = {
            str(p).lower(): (str(p), EntryStatus(str(s)))
            for p, s in self._db.execute("SELECT data_path, status FROM entries")
        }
        children: dict[str, list[str]] = {}
        order: list[DataPath] = []
        done: set[str] = set()
        for root in roots:
            root_key = root.key
            if root_key in done or root_key not in status:
                continue
            stack: list[tuple[str, int]] = [(root_key, 0)]
            on_stack = {root_key}
            while stack:
                node, child_i = stack.pop()
                if node not in children:
                    children[node] = [
                        dep
                        for dep in (
                            str(r[0]).lower()
                            for r in self._db.execute(
                                "SELECT dep_path FROM deps WHERE data_path=? AND kind='cfg'", (node,)
                            )
                        )
                        if dep in status
                    ]
                kids = children[node]
                if child_i < len(kids):
                    stack.append((node, child_i + 1))
                    kid = kids[child_i]
                    if kid in on_stack:
                        log.warning("dependency cycle: %s -> %s", node, kid)
                    elif kid not in done:
                        on_stack.add(kid)
                        stack.append((kid, 0))
                else:
                    on_stack.discard(node)
                    if node not in done:
                        done.add(node)
                        text, st = status[node]
                        if st is not EntryStatus.BUILT:
                            order.append(DataPath(text))
        return order

    def dependencies(self, data_path: DataPath, kind: str | None = None) -> list[str]:
        """Dependency paths of an entry, optionally of one kind (`cfg`, `rdm`, `texture`)."""
        if kind is None:
            rows = self._db.execute("SELECT dep_path FROM deps WHERE data_path=?", (data_path.text,))
        else:
            rows = self._db.execute("SELECT dep_path FROM deps WHERE data_path=? AND kind=?", (data_path.text, kind))
        return [str(r[0]) for r in rows]

    def dependants(self, data_path: DataPath) -> list[str]:
        """Paths of entries that depend on `data_path` (reverse of `dependencies`)."""
        rows = self._db.execute(
            "SELECT DISTINCT data_path FROM deps WHERE dep_path=? ORDER BY data_path", (data_path.text,)
        )
        return [str(r[0]) for r in rows]

    # ---- status updates ------------------------------------------------------------------
    def mark_built(self, data_path: DataPath, cache_key: str, blend_path: str, preview_path: str) -> None:
        """Record a successful build."""
        self._db.execute(
            "UPDATE entries SET status=?, cache_key=?, blend_path=?, preview_path=?, error='' WHERE data_path=?",
            (EntryStatus.BUILT.value, cache_key, blend_path, preview_path, data_path.text),
        )
        self._db.commit()

    def mark_failed(self, data_path: DataPath, error: str) -> None:
        """Record a failed build."""
        self._db.execute(
            "UPDATE entries SET status=?, error=? WHERE data_path=?",
            (EntryStatus.FAILED.value, error, data_path.text),
        )
        self._db.commit()

    # ---- queries -------------------------------------------------------------------------
    def get(self, data_path: DataPath) -> LibraryEntry | None:
        """The entry or None."""
        row = self._db.execute(f"SELECT {_COLUMNS} FROM entries WHERE data_path=?", (data_path.text,)).fetchone()
        return None if row is None else _row_to_entry(row)

    def count(self) -> int:
        """Number of entries."""
        return int(self._db.execute("SELECT COUNT(*) FROM entries").fetchone()[0])

    def search(self, text: str, limit: int = 100, folder: DataPath | None = None) -> list[LibraryEntry]:
        """Entries whose path or tags contain every word of `text` (case-insensitive)."""
        clauses: list[str] = []
        args: list[object] = []
        for word in text.split():
            pattern = f"%{_like_escape(word)}%"
            clauses.append("(data_path LIKE ? ESCAPE '\\' OR tags LIKE ? ESCAPE '\\')")
            args += [pattern, pattern]
        if folder is not None and folder.text:
            clauses.append("data_path LIKE ? ESCAPE '\\'")
            args.append(_like_escape(folder.text.rstrip("/")) + "/%")
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self._db.execute(f"SELECT {_COLUMNS} FROM entries{where} ORDER BY data_path LIMIT ?", (*args, limit))
        return [_row_to_entry(r) for r in rows]

    def folder_children(self, folder: DataPath) -> tuple[list[str], list[LibraryEntry]]:
        """Immediate subfolder names and the entries directly inside `folder` (empty text = root)."""
        prefix = folder.text.rstrip("/")
        prefix = prefix + "/" if prefix else ""
        rows = self._db.execute(
            f"SELECT {_COLUMNS} FROM entries WHERE data_path LIKE ? ESCAPE '\\' ORDER BY data_path",
            (_like_escape(prefix) + "%",),
        )
        subfolders: dict[str, str] = {}
        entries: list[LibraryEntry] = []
        for row in rows:
            rest = str(row[0])[len(prefix) :]
            head, sep, _ = rest.partition("/")
            if sep:
                subfolders.setdefault(head.lower(), head)
            else:
                entries.append(_row_to_entry(row))
        return sorted(subfolders.values(), key=str.lower), entries
