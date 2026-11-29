"""Opt-in corpus: import then export random vanilla building cfgs with their models; cfg must be byte-identical."""

from __future__ import annotations

import os
import random
from pathlib import Path

import bpy
import pytest

from anno117_tools.bridge.services.export_service import ExportService
from anno117_tools.bridge.services.import_service import ImportService


@pytest.mark.corpus
def test_corpus_roundtrip_with_models(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, corpus_sample) -> None:
    game = Path(os.environ["ANNO117_GAME_DIR"])
    monkeypatch.setenv("ANNO117_CACHE_DIR", str(tmp_path / "cache"))
    mod = tmp_path / "mod"
    bpy.context.scene.anno_project.mod_root = str(mod)
    files = sorted((game / "data" / "base" / "graphics" / "roman").rglob("*.cfg"))
    random.Random(int(os.environ.get("ANNO117_SEED", "2627"))).shuffle(files)
    files = [f for f in files if f.stat().st_size < 400_000]
    assert files
    bad: list[str] = []
    for cfg in corpus_sample(files, light=2, full=10):
        root = ImportService(bpy.context).import_now(cfg)
        issues = (
            [i.code for i in bpy.context.scene.anno_project.issues]
            if hasattr(bpy.context.scene.anno_project, "issues")
            else []
        )
        meshes = [
            o
            for o in root.children_recursive
            if o.type == "MESH" and not o.data.get("anno_placeholder") and len(o.data.vertices) and not o.vertex_groups
        ]
        placeholders = sum(1 for o in root.children_recursive if o.type == "MESH" and o.data.get("anno_placeholder"))
        report = ExportService(bpy.context).export_now(root)
        out = mod.joinpath(*root.anno.asset.data_path.split("/"))
        rdms = [p for p in report.written if p.suffix == ".rdm"]
        same = out.is_file() and out.read_bytes() == cfg.read_bytes()
        print(
            f"RT {cfg.name} meshes={len(meshes)} placeholders={placeholders} same={same}"
            f" rdm_written={len(rdms)} issues={issues}"
            f" report={[i.code for i in report.issues]}"
        )
        if not same:
            bad.append(cfg.name)
        for obj in [root, *root.children_recursive]:
            bpy.data.objects.remove(obj)
        if meshes:
            edited_root = ImportService(bpy.context).import_now(cfg)
            target = next(
                o
                for o in edited_root.children_recursive
                if o.type == "MESH"
                and o.data.get("anno_placeholder") is None
                and o.data.vertices
                and not o.vertex_groups
            )
            for v in target.data.vertices:
                v.co.x += 0.25
            written = [p.name for p in ExportService(bpy.context).export_now(edited_root).written]
            print(f"RT edit {cfg.name} mesh={target.name} written={written}")
            for obj in [edited_root, *edited_root.children_recursive]:
                bpy.data.objects.remove(obj)
    bpy.context.scene.anno_project.mod_root = ""
    assert not bad, bad
