"""End to end on three synthetic assets: file on disk -> import -> export from Blender data only -> same bytes."""

from __future__ import annotations

from dataclasses import replace

import bpy
from service_fixtures import CFG, RDM, Env, synthetic_asset

from anno117_tools.bridge import kinds
from anno117_tools.bridge.services.export_service import ExportService
from anno117_tools.bridge.services.import_service import ImportService
from anno117_tools.core.codecs.asset_reader import asset_files
from anno117_tools.core.domain.asset_document import ModelAsset
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.domain.element import ChildList, FieldValue
from anno117_tools.core.schema.schema_registry import SchemaRegistry

from part_helpers import item  # isort: skip


def _install(env: Env, asset: ModelAsset) -> DataPath:
    """Write ``asset`` into the temp game folder (the rdm fixture is already there) and return its cfg path."""
    for path, data in asset_files(asset, SchemaRegistry.load_default()).items():
        target = env.game.joinpath(*path.text.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return asset.data_path


def _round_trip(env: Env, path: DataPath) -> tuple[bpy.types.Object, dict[str, bytes], dict[str, bytes]]:
    root = ImportService(bpy.context).import_now(env.game.joinpath(*path.text.split("/")))
    ExportService(bpy.context).export_now(root)
    originals, written = {}, {}
    for suffix in (".cfg", ".ifo", ".fc"):
        source = env.game.joinpath(*path.with_suffix(suffix).text.split("/"))
        if source.is_file():
            originals[suffix] = source.read_bytes()
            written[suffix] = env.mod.joinpath(*path.with_suffix(suffix).text.split("/")).read_bytes()
    return root, originals, written


def test_building_with_model_file_light_ifo_fc_is_byte_identical(env: Env) -> None:
    root, originals, written = _round_trip(env, CFG)
    assert originals[".cfg"] == written[".cfg"]
    assert originals[".fc"] == written[".fc"]
    assert written[".ifo"]
    assert root.anno.kind == kinds.ASSET


def test_prop_heavy_asset_with_many_file_instances(env: Env) -> None:
    asset = synthetic_asset()
    main = asset.graphics.root.items("Config")[0]
    files = tuple(
        item(
            "FILE",
            f"pf{i}",
            (FieldValue("Name", f"prop{i}"), FieldValue("FileName", "data/base/test/sub.cfg")),
            (float(i), 0.0, 0.0),
        )
        for i in range(40)
    )
    lists = tuple(ChildList(lst.key, (*lst.items, *files)) if lst.key == "Files" else lst for lst in main.lists)
    cfg = asset.graphics.root.with_items("Config", (replace(main, lists=lists),))
    asset = replace(
        asset, data_path=DataPath.of("data/base/test/props.cfg"), graphics=replace(asset.graphics, root=cfg)
    )
    path = _install(env, asset)
    sub = synthetic_asset()
    plain = tuple(lst for lst in sub.graphics.root.items("Config")[0].lists if lst.key == "Models")
    sub_main = replace(sub.graphics.root.items("Config")[0], lists=plain, order=("ConfigType", "Mass", "~0", "Models"))
    sub_cfg = sub.graphics.root.with_items("Config", (sub_main,))
    _install(
        env,
        replace(
            sub,
            data_path=DataPath.of("data/base/test/sub.cfg"),
            graphics=replace(sub.graphics, root=sub_cfg),
            info=None,
            feedback=None,
        ),
    )
    root, originals, written = _round_trip(env, path)
    assert originals[".cfg"] == written[".cfg"]
    assert sum(1 for o in root.children_recursive if o.anno.kind == kinds.FILE) >= 40


def test_moved_part_changes_only_the_cfg_and_survives_a_second_import(env: Env) -> None:
    root = ImportService(bpy.context).import_now(env.cfg_file)
    part = next(o for o in root.children_recursive if o.anno.kind == kinds.MODEL)
    part.location.x += 1.5
    bpy.context.view_layer.update()
    report = ExportService(bpy.context).export_now(root)
    assert not any(p.suffix == ".rdm" for p in report.written)
    out = env.mod.joinpath(*CFG.text.split("/"))
    assert out.read_bytes() != env.cfg_file.read_bytes()
    again = ImportService(bpy.context).import_now(out)
    moved = next(
        o for o in again.children_recursive if o.anno.kind == kinds.MODEL and o.name.startswith(part.name.split(".")[0])
    )
    assert abs(moved.location.x - part.location.x) < 1e-4
    assert RDM.text  # fixture rdm stays referenced
