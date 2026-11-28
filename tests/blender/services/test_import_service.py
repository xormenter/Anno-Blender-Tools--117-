"""ImportService on a synthetic asset in a temp game folder."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

import bpy
import pytest
from service_fixtures import CFG, RDM, Env

from anno117_tools.bridge import kinds
from anno117_tools.bridge.services import import_service
from anno117_tools.bridge.services.import_service import ImportService
from anno117_tools.bridge.services.project_service import ProjectService
from anno117_tools.core.domain.data_path import DataPath


def _kinds(root: bpy.types.Object) -> list[str]:
    return sorted(o.anno.kind for o in bpy.data.objects if o.anno.kind != kinds.NONE and o != root)


def test_import_builds_everything_and_logs_timings(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    reads: list[int] = []
    original = import_service.read_rdm_meshes

    def counting(data: bytes) -> object:
        reads.append(1)
        return original(data)

    monkeypatch.setattr(import_service, "read_rdm_meshes", counting)
    records: list[str] = []

    class Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record.getMessage())

    logger = logging.getLogger(import_service.__name__)
    handler = Capture()
    logger.addHandler(handler)
    old_level = logger.level
    logger.setLevel(logging.INFO)
    try:
        root = ImportService(bpy.context).import_now(env.cfg_file)
    finally:
        logger.removeHandler(handler)
        logger.setLevel(old_level)

    assert root.anno.kind == kinds.ASSET
    assert root.anno.asset.data_path == CFG.text
    assert len(reads) == 1  # the rdm was prefetched once
    found = _kinds(root)
    assert kinds.FILE in found and kinds.LIGHT in found
    assert kinds.INFO_GROUP in found and kinds.FEEDBACK_GROUP in found
    assert len(bpy.context.scene.anno_project.issues) == 0
    assert root.select_get() and bpy.context.view_layer.objects.active == root
    table = next(text for text in records if "phase timings" in text)
    for phase in ("resolve", "parse", "gather", "prefetch", "build", "resolve-refs", "finalize", "total"):
        assert phase in table
    assert root.name in bpy.data.collections[CFG.stem].objects


def test_import_by_data_path_into_given_collection(env: Env) -> None:
    collection = bpy.data.collections.new("target")
    bpy.context.scene.collection.children.link(collection)
    root = ImportService(bpy.context).import_now(CFG, collection=collection)
    assert root.name in collection.objects
    assert "asset" not in bpy.data.collections


def test_file_outside_both_roots_keeps_its_name(env: Env, tmp_path: Path) -> None:
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    for suffix in (".cfg", ".ifo", ".fc"):
        shutil.copy(env.cfg_file.with_suffix(suffix), outside / f"loose{suffix}")
    root = ImportService(bpy.context).import_now(outside / "loose.cfg")
    assert root.anno.asset.data_path == "loose.cfg"
    assert root.anno.asset.export_ifo and root.anno.asset.export_fc


def test_broken_rdm_gives_issue_and_import_continues(env: Env) -> None:
    (env.game / "data" / "base" / "test" / "tri.rdm").write_bytes(b"not an rdm")
    root = ImportService(bpy.context).import_now(env.cfg_file)
    codes = [i.code for i in bpy.context.scene.anno_project.issues]
    assert "import.model_unreadable" in codes
    assert root.anno.kind == kinds.ASSET


def test_missing_cfg_ends_with_error_and_nothing_remains(env: Env) -> None:
    before = len(bpy.data.objects), len(bpy.data.collections)
    job = ImportService(bpy.context).import_job(env.game / "data" / "base" / "test" / "nope.cfg")
    while not job.done:
        job.step()
    assert job.error is not None
    assert (len(bpy.data.objects), len(bpy.data.collections)) == before
    assert [i.code for i in bpy.context.scene.anno_project.issues] == ["import.failed"]


def test_cancel_after_build_removes_everything(env: Env) -> None:
    before = {k: len(getattr(bpy.data, k)) for k in ("objects", "collections", "meshes")}
    job = ImportService(bpy.context).import_job(env.cfg_file)
    while (progress := job.step()) is not None:
        if progress.phase == "resolve-refs":
            break
    assert len(bpy.data.objects) > before["objects"]  # built
    job.cancel()
    assert job.cancelled
    assert {k: len(getattr(bpy.data, k)) for k in before} == before


def test_cancel_during_parse_leaves_nothing(env: Env) -> None:
    before = len(bpy.data.objects), len(bpy.data.collections)
    job = ImportService(bpy.context).import_job(env.cfg_file)
    job.step()
    job.cancel()
    assert (len(bpy.data.objects), len(bpy.data.collections)) == before


def test_needs_confirmation(env: Env) -> None:
    service = ImportService(bpy.context)
    assert not service.needs_confirmation(env.cfg_file)
    assert not service.needs_confirmation(DataPath.of(CFG.text))
    with env.cfg_file.with_suffix(".ifo").open("r+b") as handle:
        handle.truncate(21 * 1024 * 1024)
    assert service.needs_confirmation(env.cfg_file)
    assert service.needs_confirmation(CFG)


def test_project_service(env: Env) -> None:
    project = ProjectService(bpy.context)
    assert project.game_dir == env.game and project.mod_root == env.mod
    assert [type(s).__name__ for s in project.file_system().sources] == ["DirectorySource", "DirectorySource"]
    assert project.registry() is project.registry()
    assert project.asset_index() is None and project.known_guids() is None
    assert project.ensure_ready() == []
    shutil.rmtree(env.game / "data" / "shaders")
    assert [i.code for i in project.ensure_ready()] == ["project.no_shaders"]
    shutil.rmtree(env.game / "data")
    assert [i.code for i in project.ensure_ready()] == ["project.no_data_dir"]
    assert RDM.text.endswith("tri.rdm")
