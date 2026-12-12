"""Builds library cache blends in background Blender workers, dependency first and resumable (04 §3)."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import bpy

from ...core.domain.data_path import DataPath
from ...core.errors import AnnoError
from ...core.infra.content_hash import hash_bytes
from ...core.infra.settings import Settings
from ...core.library.cache_key import compute_cache_key
from ...core.library.catalogs import catalog_path_for
from ...core.library.library_index import EntryStatus, LibraryIndex
from ...core.validation.issue import Issue, Severity
from ...core.vfs.directory_source import DirectorySource
from ...core.vfs.layered_file_system import LayeredFileSystem
from ...core.vfs.path_resolver import model_path_candidates, texture_candidates
from ..error_log import report_error
from ..jobs.job import CancelToken, Job, JobGenerator, Progress
from ..jobs.process_worker import ProcessWorker
from ..session_state import get_session
from ..timer_registry import add_timer
from .asset_library_registration import register_asset_library, write_library_catalogs
from .library_linker import cache_blend_path

log = logging.getLogger(__name__)

MIN_BATCH = 25
MAX_BATCH = 100
CREATE_NO_WINDOW = 0x08000000
BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
STALE_JOB_SECONDS = 24 * 3600
_JOB_DIR = re.compile(r"[0-9a-f]{32}")
PREVIEW_POLL_SECONDS = 2.0
GROUP = "library"
PREVIEW_WORKER = "library:previews"
WORKER_SCRIPT = Path(__file__).with_name("worker_main.py")
IDLE_SLEEP_SECONDS = 0.02
_ALL = 10**9


def _refresh_when_done(worker: ProcessWorker) -> float | None:
    """Timer: once the preview worker has exited, refresh the asset browsers and redraw so the previews show up."""
    if worker.active:
        return PREVIEW_POLL_SECONDS
    workers = get_session().workers
    for name in [n for n, w in workers.items() if w is worker]:
        del workers[name]
    code = worker.process.returncode
    if code and not worker.cancelled:
        report_error("the preview worker failed", AnnoError(f"exit code {code}"), logger=log)
    try:
        bpy.ops.asset.library_refresh()
    except Exception:
        log.debug("asset library refresh failed", exc_info=True)
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            area.tag_redraw()
    return None


@dataclass(frozen=True, slots=True)
class BuildReport:
    """Result of a build job."""

    built: tuple[DataPath, ...] = ()
    failed: tuple[DataPath, ...] = ()
    issues: tuple[Issue, ...] = ()
    wall_seconds: float = 0.0
    entry_seconds: float = 0.0  # sum of the per-entry times reported by the workers
    startup_seconds: float = 0.0  # sum of the worker start-up times (process start to first entry)
    worker_launches: int = 0


@dataclass(slots=True)
class _Batch:
    """The entries of one worker launch and its process."""

    index: int
    paths: list[DataPath]
    process: subprocess.Popen[bytes] | None = None
    job_file: Path | None = None
    result_file: Path | None = None
    log_file: Path | None = None
    seen: int = 0
    startup: float = 0.0
    finished: bool = False


@dataclass(slots=True)
class _State:
    batches: list[_Batch] = field(default_factory=list)

    def kill_all(self) -> None:
        for batch in self.batches:
            process = batch.process
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()


class LibraryBuildService:
    """Plans and runs library builds as cancellable jobs; results go into the ``LibraryIndex``."""

    def __init__(
        self,
        settings: Settings,
        index: LibraryIndex,
        *,
        cache_root: Path | None = None,
        previews: bool | None = None,
        defer_previews: bool = True,
        register_library: bool = True,
        blender_binary: str | None = None,
    ) -> None:
        self.settings = settings
        self.index = index
        self.previews = settings.build_previews if previews is None else previews
        self.defer_previews = defer_previews  # render previews in a low-priority pass after the build
        self.register_library = register_library
        self.blender_binary = blender_binary or bpy.app.binary_path
        self.cache_root = cache_root or settings.cache_dir / self._fingerprint()
        sources = [DirectorySource(settings.game_dir, "game")] if settings.game_dir is not None else []
        self._fs = LayeredFileSystem(sources)

    def _fingerprint(self) -> str:
        """Folder name of this game's cache: hash of the game exe / version file (mtime+size), stored in the index.

        Falls back to the stored meta ``game_fingerprint``, then to a hash of the game folder path.
        """
        real = _game_fingerprint(self.settings.game_dir)
        if real:
            if self.index.get_meta("game_fingerprint") != real:
                self.index.set_meta("game_fingerprint", real)
            return real
        stored = self.index.get_meta("game_fingerprint")
        if stored:
            return stored
        game = str(self.settings.game_dir or "").lower()
        value = hash_bytes(game.encode("utf-8"))[:12]
        self.index.set_meta("game_fingerprint", value)
        return value

    # ------------------------------------------------------------------ public jobs
    def ensure_built(self, data_paths: list[DataPath]) -> Job:
        """Build the unbuilt / stale entries among ``data_paths`` and their sub-cfgs, dependencies first."""
        return self._job("Build library entries", list(data_paths))

    def build_folder(self, folder: DataPath) -> Job:
        """Eager build of every cfg below ``folder`` (04 §3.5)."""
        paths = [e.data_path for e in self.index.search("", limit=_ALL, folder=folder)]
        return self._job(f"Build {folder.text}", paths)

    def build_all(self) -> Job:
        """Build the whole library (resumable: built entries are skipped)."""
        paths = [e.data_path for e in self.index.search("", limit=_ALL)]
        return self._job("Build entire library", paths)

    def _job(self, name: str, paths: list[DataPath]) -> Job:
        return Job(name, lambda token: self._run(token, paths), group=GROUP)

    # ------------------------------------------------------------------ the job
    def _run(self, token: CancelToken, requested: list[DataPath]) -> JobGenerator:
        started = time.perf_counter()
        order = self.index.entries_to_build(requested)
        total = len(order)
        yield Progress("plan", 0.0, f"{total} entries", 0, total)
        if total == 0:
            return BuildReport()
        batches = self._plan(order)
        chunk_of = {p.key: b.index for b in batches for p in b.paths}
        needs = {b.index: self._needs(b, chunk_of) for b in batches}
        state = _State(batches)
        jobs_dir = self.cache_root / "jobs" / uuid.uuid4().hex
        jobs_dir.mkdir(parents=True, exist_ok=True)
        pending = list(batches)
        running: list[_Batch] = []
        done_chunks: set[int] = set()
        built: list[DataPath] = []
        failed: list[DataPath] = []
        issues: list[Issue] = []
        entry_seconds = startup_seconds = 0.0
        launches = 0
        try:
            while pending or running:
                busy = False
                for batch in [b for b in pending if needs[b.index] <= done_chunks]:
                    if len(running) >= max(1, self.settings.worker_count):
                        break
                    pending.remove(batch)
                    busy = True
                    try:
                        self._launch(batch, jobs_dir)
                    except OSError as exc:
                        report_error(f"cannot start a worker ({self.blender_binary})", logger=log)
                        self._fail_unfinished(batch, f"cannot start Blender: {exc}", failed, issues)
                        done_chunks.add(batch.index)
                        continue
                    running.append(batch)
                    launches += 1
                for batch in list(running):
                    for record in self._new_records(batch):
                        busy = True
                        seconds = self._finish_entry(record, built, failed, issues)
                        entry_seconds += seconds
                    process = batch.process
                    assert process is not None
                    if process.poll() is not None:
                        for record in self._new_records(batch):
                            entry_seconds += self._finish_entry(record, built, failed, issues)
                        reason = f"worker exited with code {process.returncode} before building it"
                        self._fail_unfinished(batch, reason, failed, issues)
                        startup_seconds += batch.startup
                        running.remove(batch)
                        done_chunks.add(batch.index)
                        busy = True
                done = len(built) + len(failed)
                yield Progress("build", done / total, f"{done}/{total}", len(built), total)
                if not busy:
                    time.sleep(IDLE_SLEEP_SECONDS)
        finally:
            state.kill_all()
            shutil.rmtree(jobs_dir, ignore_errors=True)
        self._publish_library()
        if self.previews and self.defer_previews and built:
            self._spawn_preview_worker(built)
        return BuildReport(
            tuple(built),
            tuple(failed),
            tuple(issues),
            time.perf_counter() - started,
            entry_seconds,
            startup_seconds,
            launches,
        )

    def _spawn_preview_worker(self, paths: list[DataPath]) -> None:
        """Start one detached low-priority worker that renders the previews of ``paths`` (not waited for).

        It rewrites each cache blend with its embedded preview and writes the png the library panel shows.
        """
        try:
            root = self.cache_root / "jobs"
            self._remove_stale_jobs(root)
            folder = root / f"previews-{uuid.uuid4().hex}"
            folder.mkdir(parents=True, exist_ok=True)
            job_file = folder / "job.json"
            entries = [{"data_path": p.text, "out_path": str(cache_blend_path(self.cache_root, p))} for p in paths]
            job: dict[str, Any] = {
                "game_dir": str(self.settings.game_dir),
                "cache_dir": str(self.settings.cache_dir),
                "cache_root": str(self.cache_root),
                "previews": True,
                "preview_engine": self.settings.preview_engine,
                "skip_existing_previews": True,
                "result_path": str(folder / "result.json"),
                "entries": entries,
            }
            job_file.write_text(json.dumps(job), encoding="utf-8")
            command = [self.blender_binary, "-b", "--factory-startup", "--python-exit-code", "1"]
            command += ["-P", str(WORKER_SCRIPT), "--", str(job_file)]
            flags = (CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS) if os.name == "nt" else 0
            with (folder / "worker.log").open("wb") as sink:
                process = subprocess.Popen(command, stdout=sink, stderr=subprocess.STDOUT, creationflags=flags)
            log.info("preview worker started for %d entries", len(paths))
            worker = ProcessWorker(process)
            workers = get_session().workers
            previous = workers.get(PREVIEW_WORKER)
            name = PREVIEW_WORKER if previous is None or not previous.active else f"{PREVIEW_WORKER}:{process.pid}"
            workers[name] = worker
            if not bpy.app.background:
                add_timer(__name__, lambda: _refresh_when_done(worker), PREVIEW_POLL_SECONDS)
        except OSError:
            report_error("cannot start the preview worker", logger=log)

    @staticmethod
    def _remove_stale_jobs(root: Path) -> None:
        """Delete preview job folders of earlier sessions (a running worker is never that old)."""
        limit = time.time() - STALE_JOB_SECONDS
        if not root.is_dir():
            return
        stale = [p for p in root.iterdir() if p.name.startswith("previews-") or _JOB_DIR.fullmatch(p.name)]
        for old in stale:
            try:
                if old.stat().st_mtime < limit:
                    shutil.rmtree(old, ignore_errors=True)
            except OSError:
                continue

    def _plan(self, order: list[DataPath]) -> list[_Batch]:
        """Split the dependency-ordered entries into batches of at least ``MIN_BATCH``, one per worker at most."""
        workers = max(1, self.settings.worker_count)
        size = max(MIN_BATCH, min(MAX_BATCH, -(-len(order) // workers)))
        return [_Batch(i, order[start : start + size]) for i, start in enumerate(range(0, len(order), size))]

    def _needs(self, batch: _Batch, chunk_of: dict[str, int]) -> set[int]:
        """Earlier batches that must be finished before ``batch`` starts (sub-files are linked from their blends)."""
        needed: set[int] = set()
        for path in batch.paths:
            for dep in self.index.dependencies(path, "cfg"):
                other = chunk_of.get(dep.lower())
                if other is not None and other < batch.index:
                    needed.add(other)
        return needed

    def _launch(self, batch: _Batch, jobs_dir: Path) -> None:
        batch.job_file = jobs_dir / f"batch{batch.index}.job.json"
        batch.result_file = jobs_dir / f"batch{batch.index}.result.json"
        batch.log_file = jobs_dir / f"batch{batch.index}.log"
        entries = [{"data_path": p.text, "out_path": str(cache_blend_path(self.cache_root, p))} for p in batch.paths]
        job: dict[str, Any] = {
            "game_dir": str(self.settings.game_dir),
            "cache_dir": str(self.settings.cache_dir),
            "cache_root": str(self.cache_root),
            "previews": self.previews and not self.defer_previews,
            "preview_engine": self.settings.preview_engine,
            "result_path": str(batch.result_file),
            "entries": entries,
        }
        batch.job_file.write_text(json.dumps(job), encoding="utf-8")
        command = [
            self.blender_binary,
            "-b",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "-P",
            str(WORKER_SCRIPT),
            "--",
            str(batch.job_file),
        ]
        flags = CREATE_NO_WINDOW if os.name == "nt" else 0
        with batch.log_file.open("wb") as sink:
            batch.process = subprocess.Popen(command, stdout=sink, stderr=subprocess.STDOUT, creationflags=flags)
        log.info("worker %d started for %d entries", batch.index, len(batch.paths))

    @staticmethod
    def _new_records(batch: _Batch) -> list[dict[str, Any]]:
        """Result records written by the worker since the last call."""
        if batch.result_file is None or not batch.result_file.is_file():
            return []
        try:
            payload = json.loads(batch.result_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []  # being replaced; read it on the next poll
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            return []
        try:
            batch.startup = float(payload.get("startup_seconds", 0.0))
        except (TypeError, ValueError):
            batch.startup = 0.0
        raw = payload["results"][batch.seen :]
        batch.seen += len(raw)
        records: list[dict[str, Any]] = []
        for index, item in enumerate(raw, batch.seen - len(raw)):
            if isinstance(item, dict) and isinstance(item.get("data_path"), str):
                records.append(item)
            else:  # a bad record fails its own entry (the batch's paths are in order)
                bad: dict[str, Any] = {"ok": False, "error": "malformed worker result", "issues": []}
                bad["data_path"] = batch.paths[index].text if index < len(batch.paths) else ""
                records.append(bad)
        return records

    def _finish_entry(
        self, record: dict[str, Any], built: list[DataPath], failed: list[DataPath], issues: list[Issue]
    ) -> float:
        """Record one worker result in the index; returns the entry's build seconds."""
        path = DataPath.of(str(record["data_path"]))
        if record.get("ok"):
            try:
                key = self._cache_key(path)
                blend = str(record["blend_path"])
                preview = str(record.get("preview_path", ""))
                if not preview and self.previews and self.defer_previews:
                    preview = str(Path(blend).with_suffix(".png"))  # written later by the preview pass
                self.index.mark_built(path, key, blend, preview)
            except Exception as exc:
                log.exception("cannot record the build of %s", path)
                self._fail(path, f"{type(exc).__name__}: {exc}", failed, issues)
            else:
                built.append(path)
                issues.extend(Issue(Severity(sev), code, msg, path=path.text) for sev, code, msg in record["issues"])
        else:
            self._fail(path, str(record.get("error", "unknown error")), failed, issues)
        return float(record.get("seconds", 0.0))

    def _fail(self, path: DataPath, error: str, failed: list[DataPath], issues: list[Issue]) -> None:
        self.index.mark_failed(path, error)
        report_error(f"library build of {path} failed", AnnoError(error), logger=log)
        failed.append(path)
        issues.append(Issue(Severity.ERROR, "library.build_failed", f"{path.text}: {error}", path=path.text))

    def _fail_unfinished(self, batch: _Batch, reason: str, failed: list[DataPath], issues: list[Issue]) -> None:
        """Entries without a result after the worker ended (crash, kill, no start) fail with ``reason``."""
        tail = ""
        if batch.log_file is not None and batch.log_file.is_file():
            tail = batch.log_file.read_text(encoding="utf-8", errors="replace")[-300:]
        for path in batch.paths[batch.seen :]:
            self._fail(path, f"{reason}. {tail}".strip(), failed, issues)
        batch.seen = len(batch.paths)

    def _cache_key(self, path: DataPath) -> str:
        """Key over the cfg hash, sub-cfg keys and the hashes of the rdm and texture files it uses."""
        entry = self.index.get(path)
        assert entry is not None
        hashes: dict[str, str] = {}
        for dep in self.index.dependencies(path, "cfg"):
            other = self.index.get(DataPath(dep))
            hashes[dep] = other.cache_key if other is not None else ""
        for dep in self.index.dependencies(path, "rdm"):
            hashes[dep] = self._file_hash(model_path_candidates(dep))
        for dep in self.index.dependencies(path, "texture"):
            hashes[dep] = self._file_hash(texture_candidates(dep, self.settings.texture_quality))
        return compute_cache_key(entry.file_hash, hashes)

    def _file_hash(self, candidates: list[DataPath]) -> str:
        for candidate in candidates:
            if self._fs.exists(candidate):
                return hash_bytes(self._fs.read(candidate))
        return "missing"

    def _publish_library(self) -> None:
        """Catalog file of all built entries and the asset library registration."""
        try:
            built = [e for e in self.index.search("", limit=_ALL) if e.status is EntryStatus.BUILT]
            write_library_catalogs(self.cache_root, {catalog_path_for(e.data_path) for e in built})
            if self.register_library:
                register_asset_library(self.cache_root)
        except Exception:
            report_error(f"could not publish the asset library at {self.cache_root}", logger=log)


# The unpacked game folder has no exe: data/rda_hashes.json (checksums of the game's rda archives) changes with
# every patch and is the real version marker there. The exe / version names are kept for a full install.
_CONTENT_VERSION_FILE = "data/rda_hashes.json"
# The unpacked game folder has no exe: data/rda_hashes.json (checksums of the game's rda archives) changes with
# every patch and is the real version marker there. The exe / version names are kept for a full install.
_CONTENT_VERSION_FILE = "data/rda_hashes.json"
_VERSION_CANDIDATES = (
    "Bin/Win64/Anno117.exe",
    "Bin/Win64/Anno 117.exe",
    "Anno117.exe",
    "version.txt",
    "Version.txt",
    "version.json",
)


def _game_fingerprint(game_dir: Path | None) -> str:
    """Hash of data/rda_hashes.json, else of mtime and size of the first existing exe / version file; empty if none."""
    if game_dir is None:
        return ""
    try:
        return hash_bytes((game_dir / _CONTENT_VERSION_FILE).read_bytes())[:12]
    except OSError:
        pass
    for name in _VERSION_CANDIDATES:
        try:
            info = (game_dir / name).stat()
        except OSError:
            continue
        return hash_bytes(f"{name}|{info.st_size}|{int(info.st_mtime)}".encode())[:12]
    return ""
