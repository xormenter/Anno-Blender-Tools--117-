"""ImportService: cfg (+ ifo, fc, rdm) -> Blender objects as a cancellable job (PLAN 03 §2)."""

from __future__ import annotations

import logging
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import bpy

from ...core.codecs.asset_reader import LARGE_FILE_BYTES, read_asset
from ...core.domain.asset_document import ModelAsset
from ...core.domain.data_path import DataPath
from ...core.domain.element import Element
from ...core.errors import AnnoError
from ...core.geometry.rdm_mesh_reader import read_rdm_meshes
from ...core.library.library_index import LibraryIndex, bulk_stats
from ...core.schema.field_spec import FieldKind
from ...core.schema.schema_registry import SchemaRegistry
from ...core.validation.issue import Issue, Severity
from ...core.vfs.directory_source import DirectorySource
from ...core.vfs.layered_file_system import LayeredFileSystem
from ...core.vfs.path_resolver import lod_paths, model_path_candidates, relative_data_path
from ..jobs.job import CancelToken, Job, JobGenerator, PhaseTimings, Progress
from ..jobs.job_runner import run_blocking
from ..jobs.worker_pool import WorkerPool
from ..library.library_linker import LibraryLinker, open_library
from ..mapping.asset_mapper import AssetMapper
from ..mapping.build_context import BuildContext
from .project_service import ProjectService

if TYPE_CHECKING:
    from bpy.types import Collection, Context, Object

log = logging.getLogger(__name__)

POLL_SECONDS = 0.02


@dataclass(slots=True)
class _ImportState:
    """Mutable state of one running import (shared by the generator and the cleanup)."""

    cfg_file: Path | DataPath
    collection: Collection | None
    ctx: BuildContext | None = None
    pool: WorkerPool | None = None
    token: CancelToken | None = None
    linker: LibraryLinker | None = None
    library_index: LibraryIndex | None = None
    keep_index: bool = False  # a queued build job still needs the index after the import
    issues: list[Issue] = field(default_factory=list)


class ImportService:
    """Builds the import job. Orchestration only: parsing, mapping and validation live in core and the mappers."""

    def __init__(self, context: Context, project: ProjectService | None = None, *, ensure_library: bool = True) -> None:
        self.context = context
        self.ensure_library = ensure_library  # False in library workers: they link sub-files themselves
        self.project = project or ProjectService(context)

    def needs_confirmation(self, cfg_file: Path | DataPath) -> bool:
        """True when the cfg or its ifo / fc is larger than 20 MB (B8): the operator asks before starting."""
        for suffix in (".cfg", ".ifo", ".fc"):
            try:
                if isinstance(cfg_file, DataPath):
                    size = self.project.file_system().stat(cfg_file.with_suffix(suffix)).size
                else:
                    size = cfg_file.with_suffix(suffix).stat().st_size
            except (OSError, AnnoError):
                continue
            if size > LARGE_FILE_BYTES:
                return True
        return False

    def import_now(self, cfg_file: Path | DataPath, *, collection: Collection | None = None) -> Object:
        """Blocking import. Returns the ASSET root; raises on failure."""
        root: Object = run_blocking(self.import_job(cfg_file, collection=collection))
        return root

    def import_job(self, cfg_file: Path | DataPath, *, collection: Collection | None = None) -> Job:
        """The import as a job. Its result is the ASSET root object."""
        state = _ImportState(cfg_file, collection)
        return Job(f"Import {cfg_file.name}", lambda token: self._run(token, state), lambda: self._cleanup(state))

    # ------------------------------------------------------------------ phases

    def _run(self, token: CancelToken, st: _ImportState) -> JobGenerator:
        timings = PhaseTimings()
        st.token = token
        try:
            root = yield from self._phases(st, timings)
        except Exception as exc:
            log.exception("import of %s failed", st.cfg_file)
            failure = Issue(Severity.ERROR, "import.failed", str(exc), path=str(st.cfg_file))
            self.project.store_issues([*st.issues, failure])
            raise
        finally:
            if st.pool is not None:
                st.pool.shutdown()
            if st.library_index is not None and not st.keep_index:
                st.library_index.close()
        timings.mark(None)
        log.info("%s", timings.table(f"import {st.cfg_file}"))
        return root

    def _phases(self, st: _ImportState, timings: PhaseTimings) -> Any:
        yield Progress("resolve", 0.0, str(st.cfg_file))
        timings.mark("resolve")
        data_path, fs = self._resolve(st.cfg_file)
        registry = self.project.registry()
        st.pool = WorkerPool(self.project.settings.worker_count)

        yield Progress("parse", 0.05, data_path.name)
        timings.mark("parse")
        future = st.pool.submit(read_asset, fs, data_path, registry, st.issues)
        asset: ModelAsset = yield from self._wait(future, "parse", 0.05)

        yield Progress("gather", 0.2)
        timings.mark("gather")
        rdm_paths = self._gather_rdms(asset, registry, fs)

        yield Progress("ensure-lib", 0.22)
        timings.mark("ensure-lib")
        yield from self._ensure_lib(st, asset)

        yield Progress("prefetch", 0.25, f"{len(rdm_paths)} models")
        timings.mark("prefetch")
        prefetched = yield from self._prefetch(st, rdm_paths, fs)

        yield Progress("build", 0.6)
        timings.mark("build")
        collection = st.collection or self._new_collection(data_path)
        ctx = BuildContext(
            registry=registry,
            mappers=self.project.mappers(),
            fs=fs,
            settings=self.project.settings,
            collection=collection,
            prefetched=prefetched,
            sub_files=st.linker,
        )
        st.ctx = ctx
        if st.collection is None:
            ctx.track(collection)
        root = AssetMapper().build_asset(asset, ctx)

        yield Progress("resolve-refs", 0.85)
        timings.mark("resolve-refs")
        ctx.resolve_refs()

        yield Progress("finalize", 0.95)
        timings.mark("finalize")
        assert self.context.view_layer is not None
        self.context.view_layer.update()
        self._select(root)
        if st.linker is not None:
            st.keep_index = st.linker.start_queued_builds(self.context)
        self.project.store_issues([*st.issues, *ctx.issues])
        yield Progress("done", 1.0)
        return root

    def _resolve(self, cfg_file: Path | DataPath) -> tuple[DataPath, LayeredFileSystem]:
        """B2: the data path relative to the mod or game folder; a file outside both keeps its name."""
        base = self.project.file_system()
        if isinstance(cfg_file, DataPath):
            return cfg_file, base
        roots = [r for r in (self.project.mod_root, self.project.game_dir) if r is not None]
        relative = relative_data_path(cfg_file, roots)
        if relative is not None:
            return relative, base
        log.info("%s is outside the mod and game folders; reading it from its own folder", cfg_file)
        return DataPath.of(cfg_file.name), LayeredFileSystem([DirectorySource(cfg_file.parent, "file"), *base.sources])

    @staticmethod
    def _wait(future: Future[Any], phase: str, fraction: float) -> Any:
        """Yield progress until ``future`` is done; return (or raise) its outcome."""
        while True:
            try:
                return future.result(timeout=POLL_SECONDS)
            except FutureTimeout:
                yield Progress(phase, fraction)

    @staticmethod
    def _gather_rdms(asset: ModelAsset, registry: SchemaRegistry, fs: LayeredFileSystem) -> list[DataPath]:
        """Existing rdm files (with their LODs) referenced by PATH fields of role ``rdm`` in the cfg."""
        texts: dict[str, None] = {}
        _collect_paths(asset.graphics.root, registry, texts)
        found: dict[DataPath, None] = {}
        for text in texts:
            for candidate in model_path_candidates(text):
                if fs.exists(candidate):
                    for lod in lod_paths(candidate, fs):
                        found.setdefault(lod)
                    break
        return list(found)

    def _ensure_lib(self, st: _ImportState, asset: ModelAsset) -> Any:
        """Phase ensure-lib (03 §2 step 5): build the sub-files (FILE cfgs) the library does not have yet.

        Waits for the build job inside this job. Any failure only leaves the FILE objects as placeholders.
        """
        settings = self.project.settings
        paths = _collect_file_paths(asset.graphics.root)
        if not self.ensure_library or settings.game_dir is None or not paths:
            return
        try:
            index, service = open_library(settings)
            st.library_index = index
            st.linker = LibraryLinker(settings, index, service)
            if index.count() == 0:
                game_fs = LayeredFileSystem([DirectorySource(settings.game_dir, "game")])
                found, stats = bulk_stats(game_fs)
                index.refresh(game_fs, found, stats)
            known = [p for p in paths if index.get(p) is not None]
            if not known:
                return
            job = service.ensure_built(known)
            while not job.done:
                if st.token is not None and st.token.cancelled:
                    job.cancel()
                    return
                progress = job.step()
                if progress is not None:
                    yield Progress("ensure-lib", 0.22, progress.message)
            if job.error is not None:
                raise job.error
        except Exception as exc:
            log.exception("library build for the sub-files of %s failed", st.cfg_file)
            st.issues.append(Issue(Severity.WARNING, "library.build_failed", str(exc), path=str(st.cfg_file)))

    def _prefetch(self, st: _ImportState, paths: list[DataPath], fs: LayeredFileSystem) -> Any:
        """Read and decode every rdm on the pool. A failing one becomes an issue; the mapper shows a placeholder."""
        assert st.pool is not None
        prefetched: dict[DataPath, object] = {}
        futures = st.pool.map(lambda p: read_rdm_meshes(fs.read(p)), paths)
        for index, (path, future) in enumerate(zip(paths, futures, strict=True)):
            fraction = 0.25 + 0.35 * (index / max(1, len(paths)))
            try:
                prefetched[path] = yield from self._wait(future, "prefetch", fraction)
            except Exception as exc:
                log.exception("cannot read model %s", path)
                st.issues.append(Issue(Severity.ERROR, "import.model_unreadable", f"{path}: {exc}", path=path.text))
        return prefetched

    def _new_collection(self, data_path: DataPath) -> Collection:
        collection = bpy.data.collections.new(data_path.stem)
        assert self.context.scene is not None
        self.context.scene.collection.children.link(collection)
        return collection

    def _select(self, root: Object) -> None:
        view_layer = self.context.view_layer
        assert view_layer is not None
        for obj in view_layer.objects:
            obj.select_set(False)
        root.select_set(True)
        view_layer.objects.active = root

    @staticmethod
    def _cleanup(st: _ImportState) -> None:
        """Cancel or failure: remove everything this import created."""
        if st.pool is not None:
            st.pool.shutdown()
        if st.ctx is not None:
            st.ctx.remove_created()


def _collect_file_paths(element: Element) -> list[DataPath]:
    """``FileName`` of every FILE element below ``element`` (each cfg once)."""
    found: dict[DataPath, None] = {}
    if element.spec == "FILE":
        name = element.value("FileName")
        if isinstance(name, str) and name:
            found.setdefault(DataPath.of(name))
    for child_list in element.lists:
        for child in child_list.items:
            for path in _collect_file_paths(child):
                found.setdefault(path)
    return list(found)


def _collect_paths(element: Element, registry: SchemaRegistry, out: dict[str, None]) -> None:
    """PATH values of role ``rdm`` in ``element`` and everything below it."""
    if registry.has_spec(element.spec):
        spec = registry.spec(element.spec)
        for value in element.fields:
            field_spec = spec.field(value.key)
            if (
                field_spec is not None
                and field_spec.kind == FieldKind.PATH
                and field_spec.path_role == "rdm"
                and isinstance(value.value, str)
                and value.value
            ):
                out.setdefault(value.value)
    for child_list in element.lists:
        for child in child_list.items:
            _collect_paths(child, registry, out)
