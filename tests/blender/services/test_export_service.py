"""ExportService: round trips of the synthetic asset into a temp mod folder."""

from __future__ import annotations

import os
import random
import time
from pathlib import Path

import bpy
import pytest
from service_fixtures import CFG, Env

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping.asset_mapper import AssetMapper
from anno117_tools.bridge.services import export_service
from anno117_tools.bridge.services.export_service import TEMP_PREFIX, ExportService
from anno117_tools.bridge.services.import_service import ImportService
from anno117_tools.core.errors import ExportBlockedError, WriteError
from anno117_tools.core.validation.issue import Issue, Severity


def _import(env: Env) -> bpy.types.Object:
    return ImportService(bpy.context).import_now(env.cfg_file)


def _mod_file(env: Env, suffix: str) -> bytes:
    return env.mod.joinpath(*CFG.with_suffix(suffix).text.split("/")).read_bytes()


def test_unchanged_export_is_byte_identical_and_second_export_writes_nothing(env: Env) -> None:
    root = _import(env)
    report = ExportService(bpy.context).export_now(root)
    assert sorted(p.suffix for p in report.written) == [".cfg", ".fc", ".ifo"]
    assert not any(p.suffix == ".rdm" for p in report.written)
    assert _mod_file(env, ".cfg") == env.cfg_file.read_bytes()
    assert _mod_file(env, ".fc") == env.cfg_file.with_suffix(".fc").read_bytes()
    assert _mod_file(env, ".ifo")  # lenient: present and non-empty
    assert not [p for p in env.mod.iterdir() if p.name.startswith(TEMP_PREFIX)]
    again = ExportService(bpy.context).export_now(root)
    assert again.written == () and len(again.skipped) == 3


def test_moving_a_part_changes_only_the_cfg(env: Env) -> None:
    root = _import(env)
    service = ExportService(bpy.context)
    service.export_now(root)
    part = next(o for o in bpy.data.objects if o.anno.kind == kinds.MODEL and o.name.startswith("roof"))
    part.location.x += 2.0
    bpy.context.view_layer.update()
    report = service.export_now(root)
    assert [p.suffix for p in report.written] == [".cfg"]
    assert _mod_file(env, ".cfg") != env.cfg_file.read_bytes()


def test_export_flags_skip_files(env: Env) -> None:
    root = _import(env)
    root.anno.asset.export_cfg = False
    root.anno.asset.export_fc = False
    report = ExportService(bpy.context).export_now(root)
    assert [p.suffix for p in report.written] == [".ifo"]


def test_export_into_game_dir_is_refused(env: Env) -> None:
    root = _import(env)
    service = ExportService(bpy.context)
    with pytest.raises(ExportBlockedError):
        service.export_now(root, target_root=env.game / "out")
    bpy.context.scene.anno_project.mod_root = str(env.game / "mod")
    with pytest.raises(ExportBlockedError):
        service.export_now(root)
    assert not (env.game / "out").exists() and not (env.game / "mod").exists()


def test_no_mod_root_blocks(env: Env) -> None:
    root = _import(env)
    bpy.context.scene.anno_project.mod_root = ""
    with pytest.raises(ExportBlockedError, match="Set a mod folder first"):
        ExportService(bpy.context).export_now(root)


def test_explicit_target_root(env: Env) -> None:
    root = _import(env)
    target = env.mod.parent / "other"
    report = ExportService(bpy.context).export_now(root, target_root=target)
    assert report.target_root == target and (target / "data" / "base" / "test" / "asset.cfg").is_file()


def test_extract_failure_blocks_and_writes_nothing(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _import(env)

    def boom(self: AssetMapper, root: bpy.types.Object, ctx: object) -> None:
        raise WriteError("bad element", uid="u1")

    monkeypatch.setattr(AssetMapper, "extract_asset", boom)
    with pytest.raises(ExportBlockedError, match="bad element"):
        ExportService(bpy.context).export_now(root)
    assert list(env.mod.iterdir()) == []
    assert [i.code for i in bpy.context.scene.anno_project.issues] == ["export.failed"]


def test_warnings_block_only_on_request(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _import(env)
    warning = Issue(Severity.WARNING, "test.warn", "careful")
    monkeypatch.setattr(export_service.Validator, "run", lambda self, target: [warning])
    service = ExportService(bpy.context)
    with pytest.raises(ExportBlockedError):
        service.export_now(root, block_on_warnings=True)
    assert service.export_now(root, block_on_warnings=True, force_warnings=True).issues == (warning,)
    assert service.export_now(root).issues == (warning,)


@pytest.mark.corpus
def test_corpus_import_export_timing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, corpus_sample) -> None:
    """Opt-in: import and export vanilla buildings, report timings, cfg/fc must come back byte-identical."""
    game = Path(os.environ["ANNO117_GAME_DIR"])
    monkeypatch.setenv("ANNO117_CACHE_DIR", str(tmp_path / "cache"))
    mod = tmp_path / "mod"
    bpy.context.scene.anno_project.mod_root = str(mod)
    files = list((game / "data" / "base" / "graphics" / "roman").rglob("*.cfg"))
    random.Random(27).shuffle(files)
    files = [f for f in files[:3000] if f.with_suffix(".ifo").is_file() and 30_000 <= f.stat().st_size <= 300_000]
    same = tried = 0
    for cfg in corpus_sample(files, light=2, full=8):
        t0 = time.perf_counter()
        root = ImportService(bpy.context).import_now(cfg)
        t1 = time.perf_counter()
        report = ExportService(bpy.context).export_now(root)
        t2 = time.perf_counter()
        data_path = root.anno.asset.data_path
        out = mod.joinpath(*data_path.split("/"))
        tried += 1
        same += out.read_bytes() == cfg.read_bytes()
        print(
            f"CORPUS {cfg.name} {cfg.stat().st_size} B objects={len(root.children_recursive)} "
            f"import={t1 - t0:.2f}s export={t2 - t1:.2f}s written={len(report.written)}"
        )
        for obj in [root, *root.children_recursive]:
            bpy.data.objects.remove(obj)
    bpy.context.scene.anno_project.mod_root = ""
    assert tried and same == tried
