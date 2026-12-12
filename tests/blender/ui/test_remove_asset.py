"""anno.remove_asset: the asset, its collection and its orphaned data are gone."""

from __future__ import annotations

import bpy
from service_fixtures import Env

from anno117_tools.bridge import kinds
from anno117_tools.ui.operators.context_helpers import select_only


def test_remove_asset_deletes_everything(env: Env) -> None:
    before = {o.name for o in bpy.data.objects}
    assert bpy.ops.anno.import_asset(filepath=str(env.cfg_file)) == {"FINISHED"}
    root = next(o for o in bpy.data.objects if o.anno.kind == kinds.ASSET)
    child = next(iter(root.children_recursive))
    select_only(bpy.context, child)
    assert bpy.ops.anno.remove_asset() == {"FINISHED"}
    assert not any(o.anno.kind == kinds.ASSET for o in bpy.data.objects)
    assert {o.name for o in bpy.data.objects} == before
    assert not [m for m in bpy.data.meshes if m.users == 0]
