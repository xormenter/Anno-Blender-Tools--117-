"""anno.edit_subfile and anno.edit_subfile_copy: editable asset at the same path / at a new path."""

from __future__ import annotations

from dataclasses import replace

import bpy
from service_fixtures import Env, synthetic_asset

from anno117_tools.bridge import kinds
from anno117_tools.bridge.library.library_linker import file_data_path
from anno117_tools.core.codecs.asset_reader import asset_files
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.ui.operators.context_helpers import select_only
from anno117_tools.ui.operators.edit_subfile import valid_new_path

SUB = DataPath.of("data/base/test/sub.cfg")


def _import_with_sub(env: Env) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Import the synthetic asset (its sub.cfg does not exist yet: placeholder), then create sub.cfg in the game."""
    assert bpy.ops.anno.import_asset(filepath=str(env.cfg_file)) == {"FINISHED"}
    root = next(o for o in bpy.data.objects if o.anno.kind == kinds.ASSET)
    file_obj = next(o for o in root.children_recursive if o.anno.kind == kinds.FILE)
    sub = replace(synthetic_asset(), data_path=SUB)
    for path, data in asset_files(sub, SchemaRegistry.load_default()).items():
        if path == SUB:
            env.game.joinpath(*path.text.split("/")).write_bytes(data)
    select_only(bpy.context, file_obj)
    return root, file_obj


def test_valid_new_path() -> None:
    assert valid_new_path(" data\\mymod\\x.cfg ") == DataPath.of("data/mymod/x.cfg")
    assert valid_new_path("x.cfg") is None
    assert valid_new_path("data/../x.cfg") is None
    assert valid_new_path("data/mymod/x.rdm") is None


def test_edit_subfile_imports_an_editable_asset_at_the_same_path(env: Env) -> None:
    _root, file_obj = _import_with_sub(env)
    assert bpy.ops.anno.edit_subfile() == {"FINISHED"}
    # the self-referencing sub.cfg is also indexed and built into the library now, which links a read-only copy
    assets = [
        o
        for o in bpy.data.objects
        if o.anno.kind == kinds.ASSET and o.anno.asset.data_path == SUB.text and o.library is None
    ]
    assert len(assets) == 1
    assert file_data_path(file_obj) == SUB
    select_only(bpy.context, assets[0])
    assert bpy.ops.anno.export_asset() == {"FINISHED"}
    assert (env.mod / "data" / "base" / "test" / "sub.cfg").is_file()


def test_edit_subfile_copy_retargets_the_file_and_exports_to_the_new_path(env: Env) -> None:
    _root, file_obj = _import_with_sub(env)
    assert bpy.ops.anno.edit_subfile_copy(new_path="data/mymod/copy.cfg") == {"FINISHED"}
    new = "data/mymod/copy.cfg"
    copies = [o for o in bpy.data.objects if o.anno.kind == kinds.ASSET and o.anno.asset.data_path == new]
    assert len(copies) == 1
    assert file_data_path(file_obj) == DataPath.of(new)
    select_only(bpy.context, copies[0])
    assert bpy.ops.anno.export_asset() == {"FINISHED"}
    assert (env.mod / "data" / "mymod" / "copy.cfg").is_file()
    assert not (env.mod / "data" / "base" / "test" / "sub.cfg").exists()


def test_copy_rejects_a_bad_path_and_poll_needs_a_file(env: Env) -> None:
    root, file_obj = _import_with_sub(env)
    try:
        result = bpy.ops.anno.edit_subfile_copy(new_path="nonsense")
    except RuntimeError:
        result = {"CANCELLED"}
    assert result == {"CANCELLED"}
    assert file_data_path(file_obj) == SUB
    select_only(bpy.context, root)
    assert not bpy.ops.anno.edit_subfile.poll()
