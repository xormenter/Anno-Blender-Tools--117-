"""copy_to_asset: copies parts between assets with fresh uids, remapped refs and a lossless export."""

from __future__ import annotations

import bpy
import pytest
from service_fixtures import Env

from anno117_tools.bridge import kinds
from anno117_tools.bridge.services.copy_service import copy_to_asset
from anno117_tools.bridge.services.export_service import ExportService
from anno117_tools.bridge.services.import_service import ImportService


def _new_asset(name: str) -> bpy.types.Object:
    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)
    root.anno.kind = kinds.ASSET
    return root


def _simple(name: str, uid: str, kind: str = kinds.MODEL) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.anno.kind = kind
    obj.anno.element.uid = uid
    return obj


def test_internal_refs_remap_and_external_refs_are_reported(env: Env) -> None:
    src, dst = _new_asset("src"), _new_asset("dst")
    a, b, outside = _simple("ca", "ua"), _simple("cb", "ub"), _simple("co", "uo")
    for obj in (a, b):
        obj.parent = src
    a.location = (1, 2, 3)
    item = a.anno.element.fields.add()
    item.ref_object = b
    ext = a.anno.element.fields.add()
    ext.ref_object = outside
    sub = b.anno.element.sub_elements.add()
    sub.uid = "usub"
    bpy.context.scene.anno_project.issues.clear()
    dst.location = (10, 0, 0)
    bpy.context.view_layer.update()
    copies = copy_to_asset([a, b], dst)
    a2 = next(c for c in copies if c.name.startswith("ca"))
    b2 = next(c for c in copies if c.name.startswith("cb"))
    assert a2.parent == dst and b2.parent == dst
    assert a2.matrix_world.translation[:] == pytest.approx(a.matrix_world.translation[:])
    assert len({a.anno.element.uid, a2.anno.element.uid, b.anno.element.uid, b2.anno.element.uid}) == 4
    assert b2.anno.element.sub_elements[0].uid != "usub"
    assert a2.anno.element.fields[0].ref_object == b2
    assert a.anno.element.fields[0].ref_object == b
    assert a2.anno.element.fields[1].ref_object == outside
    assert [i.code for i in bpy.context.scene.anno_project.issues] == ["copy.external_ref"]


def test_children_are_copied_and_info_goes_to_a_created_group(env: Env) -> None:
    dst = _new_asset("dst2")
    parent = _simple("par", "up", kinds.DUMMY_GROUP)
    child = _simple("kid", "uk", kinds.DUMMY)
    child.parent = parent
    box = _simple("box", "ubx", kinds.IFO_BOX)
    copies = copy_to_asset([parent, box], dst)
    by_kind = {c.anno.kind: c for c in copies}
    assert by_kind[kinds.DUMMY_GROUP].parent.anno.kind == kinds.FEEDBACK_GROUP
    assert by_kind[kinds.IFO_BOX].parent.anno.kind == kinds.INFO_GROUP
    assert by_kind[kinds.DUMMY_GROUP].children[0].anno.kind == kinds.DUMMY
    assert by_kind[kinds.DUMMY_GROUP].children[0].anno.element.uid != "uk"


def test_rejects_non_asset_target(env: Env) -> None:
    with pytest.raises(ValueError):
        copy_to_asset([_simple("x", "ux")], _simple("y", "uy"))


def test_exported_target_contains_copied_parts(env: Env) -> None:
    root = ImportService(bpy.context).import_now(env.cfg_file)
    light = next(o for o in bpy.data.objects if o.anno.kind == kinds.LIGHT)
    copies = copy_to_asset([light], root)
    assert copies and copies[0].parent == root
    assert copies[0].anno.element.uid != light.anno.element.uid
    report = ExportService(bpy.context).export_now(root)
    cfg = next(p for p in report.written if p.suffix == ".cfg")
    text = env.mod.joinpath(*cfg.text.split("/")).read_text(encoding="utf-8", errors="replace")
    assert text.count("lamp") == 2
