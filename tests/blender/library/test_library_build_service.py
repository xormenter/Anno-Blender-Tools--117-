"""LibraryBuildService: planning, one real worker subprocess, failure and cancel paths (fake processes)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, ClassVar

import bpy
import pytest
from library_fixtures import FOLDER, LEAF, MID, SOLO, LibEnv

from anno117_tools.bridge import kinds
from anno117_tools.bridge.jobs.job_runner import run_blocking
from anno117_tools.bridge.library import library_build_service
from anno117_tools.bridge.library.cache_sub_file_provider import cache_blend_path
from anno117_tools.bridge.library.library_build_service import BuildReport, LibraryBuildService
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.library.library_index import EntryStatus


def _service(env: LibEnv, **kwargs: Any) -> LibraryBuildService:
    return LibraryBuildService(
        env.settings, env.index, cache_root=env.cache_root, previews=False, register_library=False, **kwargs
    )


class FakeProcess:
    """Stands in for a worker: never writes results; ``code`` is the exit code once it 'finished'."""

    instances: ClassVar[list[FakeProcess]] = []

    def __init__(self, command: list[str], **_: Any) -> None:
        self.command = command
        self.job = json.loads(Path(command[-1]).read_text(encoding="utf-8"))
        self.code: int | None = None
        self.killed = False
        FakeProcess.instances.append(self)

    @property
    def returncode(self) -> int | None:
        return self.code

    def poll(self) -> int | None:
        return self.code

    def kill(self) -> None:
        self.killed = True
        self.code = -9

    def wait(self) -> int | None:
        return self.code


@pytest.fixture
def fake_workers(monkeypatch: pytest.MonkeyPatch) -> type[FakeProcess]:
    FakeProcess.instances = []
    monkeypatch.setattr(library_build_service.subprocess, "Popen", FakeProcess)
    return FakeProcess


def test_one_real_worker_builds_dependencies_first(lib_env: LibEnv) -> None:
    service = _service(lib_env)
    report: BuildReport = run_blocking(service.ensure_built([MID]))

    assert [p.key for p in report.built] == [LEAF.key, MID.key]
    assert report.failed == () and report.worker_launches == 1
    assert report.startup_seconds > 0 and report.entry_seconds > 0
    for path in (LEAF, MID):
        entry = lib_env.index.get(path)
        assert entry is not None and entry.status is EntryStatus.BUILT and entry.cache_key
        assert Path(entry.blend_path) == cache_blend_path(lib_env.cache_root, path)
        assert Path(entry.blend_path).is_file()
    assert (lib_env.cache_root / "blender_assets.cats.txt").is_file()
    assert not (lib_env.cache_root / "jobs").exists() or not list((lib_env.cache_root / "jobs").iterdir())

    with bpy.data.libraries.load(str(cache_blend_path(lib_env.cache_root, MID)), link=True, assets_only=True) as (
        src,
        dst,
    ):
        dst.collections = list(src.collections)
    files = [o for o in dst.collections[0].all_objects if o.anno.kind == kinds.FILE]
    assert files and files[0].instance_collection is not None
    assert files[0].instance_collection.name == "ANNO_leaf"

    again: BuildReport = run_blocking(service.ensure_built([MID]))  # resumable: nothing left to do
    assert again.built == () and again.worker_launches == 0

    other = lib_env.index.get(SOLO)
    assert other is not None and other.status is EntryStatus.NOT_BUILT


def test_cache_key_changes_with_a_dependency_file(lib_env: LibEnv) -> None:
    service = _service(lib_env)
    first = service._cache_key(MID)
    assert first == service._cache_key(MID)
    rdm = lib_env.game.joinpath(*FOLDER.split("/"), "tri.rdm")
    rdm.write_bytes(rdm.read_bytes() + b"\0")
    assert service._cache_key(MID) != first


def test_batches_are_dependency_ordered_and_failures_become_issues(
    lib_env: LibEnv, fake_workers: type[FakeProcess]
) -> None:
    job = _service(lib_env).build_folder(DataPath.of(FOLDER))
    while not job.done:
        job.step()
        for process in fake_workers.instances:
            process.code = 3  # every worker "crashes" without a result
    report: BuildReport = job.result
    assert len(fake_workers.instances) == 1
    entries = [e["data_path"].lower() for e in fake_workers.instances[0].job["entries"]]
    assert entries.index(LEAF.key) < entries.index(MID.key) and len(entries) == 3
    assert report.built == () and len(report.failed) == 3
    assert {i.code for i in report.issues} == {"library.build_failed"}
    entry = lib_env.index.get(LEAF)
    assert entry is not None and entry.status is EntryStatus.FAILED and "code 3" in entry.error


def test_cancel_kills_the_workers(lib_env: LibEnv, fake_workers: type[FakeProcess]) -> None:
    job = _service(lib_env).build_all()
    for _ in range(3):
        job.step()
    assert fake_workers.instances
    job.cancel()
    assert job.cancelled and all(p.killed for p in fake_workers.instances)
    entry = lib_env.index.get(LEAF)
    assert entry is not None and entry.status is EntryStatus.NOT_BUILT  # untouched, still resumable


def test_batches_wait_for_the_batches_they_depend_on(
    lib_env: LibEnv, fake_workers: type[FakeProcess], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(library_build_service, "MIN_BATCH", 1)
    monkeypatch.setattr(library_build_service, "MAX_BATCH", 1)
    service = LibraryBuildService(
        lib_env.settings.__class__(
            game_dir=lib_env.settings.game_dir, cache_dir=lib_env.settings.cache_dir, worker_count=3
        ),
        lib_env.index,
        cache_root=lib_env.cache_root,
        previews=False,
        register_library=False,
    )
    job = service.ensure_built([MID, SOLO])
    for _ in range(5):
        job.step()
    started = [e["data_path"].lower() for p in fake_workers.instances for e in p.job["entries"]]
    assert LEAF.key in started and SOLO.key in started and MID.key not in started  # mid waits for leaf
    job.cancel()


def test_a_missing_blender_binary_fails_the_entries_not_the_job(lib_env: LibEnv) -> None:
    report: BuildReport = run_blocking(_service(lib_env, blender_binary="does-not-exist").ensure_built([SOLO]))
    assert report.failed == (SOLO,) and report.worker_launches == 0
    entry = lib_env.index.get(SOLO)
    assert entry is not None and entry.status is EntryStatus.FAILED and "cannot start Blender" in entry.error


def test_deferred_previews_are_rendered_after_the_build(lib_env: LibEnv) -> None:
    service = LibraryBuildService(
        lib_env.settings, lib_env.index, cache_root=lib_env.cache_root, register_library=False
    )
    report: BuildReport = run_blocking(service.ensure_built([SOLO]))
    assert report.built == (SOLO,)
    entry = lib_env.index.get(SOLO)
    assert entry is not None and entry.status is EntryStatus.BUILT
    png = cache_blend_path(lib_env.cache_root, SOLO).with_suffix(".png")
    assert Path(entry.preview_path) == png  # recorded up front, rendered by the background worker
    deadline = time.time() + 90
    while not png.is_file() and time.time() < deadline:
        time.sleep(0.2)
    assert png.is_file()
    time.sleep(1.0)  # the worker rewrites the blend after the png
    with bpy.data.libraries.load(str(cache_blend_path(lib_env.cache_root, SOLO)), link=True, assets_only=True) as (
        src,
        dst,
    ):
        dst.collections = list(src.collections)
    assert dst.collections[0].preview is not None
