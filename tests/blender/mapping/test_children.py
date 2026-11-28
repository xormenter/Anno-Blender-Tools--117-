"""build_children isolation, collect_children ownership, extract_children."""

from __future__ import annotations

import bpy
import pytest
from mapping_helpers import FakeMapper, make_extract_ctx, new_data

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.children import collect_children
from anno117_tools.bridge.mapping.mapper_registry import MapperRegistry
from anno117_tools.core.domain.element import ChildList, Element, FieldValue
from anno117_tools.core.errors import WriteError
from anno117_tools.core.validation.issue import Severity

ROOT = FakeMapper(kinds.ASSET, ("ROOT",), object_lists=("Models",))


def _obj(name: str, kind: str, list_key: str, order: int, parent: bpy.types.Object | None) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.anno.kind = kind
    obj.anno.list_key = list_key
    obj.anno.order = order
    obj.parent = parent
    return obj


def test_collect_ownership_and_sorting() -> None:
    root = _obj("root", kinds.ASSET, "", 0, None)
    b = _obj("b", kinds.MODEL, "Models", 1, root)
    a = _obj("a", kinds.MODEL, "Models", 1, root)
    first = _obj("z", kinds.MODEL, "Models", 0, root)
    nested = _obj("nested", kinds.MODEL, "Models", 2, b)  # under a part: still owned by root
    info = _obj("info", kinds.INFO_GROUP, "Models", 3, root)  # owner kind, matching list_key: included
    hidden = _obj("hidden", kinds.MODEL, "Models", 0, info)  # below an owner: not ours
    other = _obj("other", kinds.MODEL, "Dummies", 0, root)
    none = _obj("none", kinds.NONE, "Models", 0, root)
    result = collect_children(root, "Models")
    assert result == [first, a, b, nested, info]
    assert hidden not in result and other not in result and none not in result
    assert collect_children(root, "Nope") == []
    for obj in (root, a, b, first, nested, info, hidden, other, none):
        bpy.data.objects.remove(obj)


def test_build_children_sets_order_and_registers(build_ctx: BuildContext) -> None:
    build_ctx.mappers = MapperRegistry([ROOT, FakeMapper(kinds.MODEL, ("MODEL",)), FakeMapper(kinds.PART, ("*PART*",))])
    items = tuple(Element("MODEL", f"u{i}", fields=(FieldValue("Name", f"n{i}"),)) for i in range(3))
    root_el = Element("ROOT", "r", lists=(ChildList("Models", items),), order=("Models",))
    root = ROOT.build(root_el, new_data(build_ctx), build_ctx)
    kids = collect_children(root, "Models")
    assert [k.anno.order for k in kids] == [0, 1, 2]
    assert [k.anno.list_key for k in kids] == ["Models"] * 3
    assert set(build_ctx.objects_by_uid) == {"u0", "u1", "u2"}
    assert len(root.anno.element.sub_elements) == 0


def test_build_failure_becomes_part_placeholder(build_ctx: BuildContext) -> None:
    bad = FakeMapper(kinds.MODEL, ("BAD",), fail=True)
    build_ctx.mappers = MapperRegistry([ROOT, bad, FakeMapper(kinds.PART, ("*PART*",))])
    items = (Element("BAD", "x"), Element("OTHER", "y"))
    root_el = Element("ROOT", "r", lists=(ChildList("Models", items),), order=("Models",))
    root = ROOT.build(root_el, new_data(build_ctx), build_ctx)
    kids = collect_children(root, "Models")
    assert [k.anno.kind for k in kids] == [kinds.PART, kinds.PART]
    assert kids[0].anno.element.spec == "BAD"
    assert [(i.code, i.severity, i.element_uid) for i in build_ctx.issues] == [("build.failed", Severity.ERROR, "x")]


def test_build_failure_without_fallback_skips(build_ctx: BuildContext) -> None:
    bad = FakeMapper(kinds.MODEL, ("BAD",), fail=True)
    build_ctx.mappers = MapperRegistry([ROOT, bad])
    root_el = Element("ROOT", "r", lists=(ChildList("Models", (Element("BAD", "x"),)),), order=("Models",))
    root = ROOT.build(root_el, new_data(build_ctx), build_ctx)
    assert collect_children(root, "Models") == []
    assert [i.code for i in build_ctx.issues] == ["build.failed"]
    assert "x" not in build_ctx.objects_by_uid


def test_extract_children_roundtrip_and_empty_list(build_ctx: BuildContext) -> None:
    build_ctx.mappers = MapperRegistry([ROOT, FakeMapper(kinds.MODEL, ("MODEL",)), FakeMapper(kinds.PART, ("*PART*",))])
    items = (Element("MODEL", "u0", fields=(FieldValue("Name", "a"),), order=("Name",)),)
    root_el = Element(
        "ROOT", "r", lists=(ChildList("Models", items), ChildList("Empty", ())), order=("Models", "Empty")
    )
    root = ROOT.build(root_el, new_data(build_ctx), build_ctx)
    ectx = make_extract_ctx(build_ctx)
    out = ROOT.extract(root, ectx)
    assert out.items("Models") == items
    assert out.has_list("Empty") and out.items("Empty") == ()


def test_extract_children_missing_list_not_in_order_stays_absent(build_ctx: BuildContext) -> None:
    root = new_data(build_ctx)
    ectx = make_extract_ctx(build_ctx)
    el = ectx.extract_children(root, Element("ROOT", "r", order=()), ("Models",))
    assert not el.has_list("Models")


def test_extract_failure_raises_write_error(build_ctx: BuildContext) -> None:
    bad = FakeMapper(kinds.MODEL, ("BAD",))
    build_ctx.mappers = MapperRegistry([ROOT, bad, FakeMapper(kinds.PART, ("*PART*",))])
    root_el = Element("ROOT", "r", lists=(ChildList("Models", (Element("BAD", "x"),)),), order=("Models",))
    root = ROOT.build(root_el, new_data(build_ctx), build_ctx)
    bad.fail = True
    with pytest.raises(WriteError) as info:
        make_extract_ctx(build_ctx).extract_children(root, Element("ROOT", "r", order=("Models",)), ("Models",))
    assert info.value.uid == "x"


def test_uid_of_unique_per_extraction(build_ctx: BuildContext) -> None:
    a = new_data(build_ctx, "a")
    b = new_data(build_ctx, "b")
    a.anno.element.uid = b.anno.element.uid = "same"
    ectx = make_extract_ctx(build_ctx)
    ua, ub = ectx.uid_of(a), ectx.uid_of(b)
    assert ua == "same" and ub != "same"
    assert ectx.uid_of(b) == ub


def test_remove_created_and_unique_name(build_ctx: BuildContext) -> None:
    name = build_ctx.unique_name("thing")
    assert name == "thing" and build_ctx.unique_name("thing") == "thing.001"
    obj = new_data(build_ctx, "x")
    mesh = bpy.data.meshes.new("m")
    build_ctx.track(mesh)
    build_ctx.link(obj)  # linking twice is harmless
    assert build_ctx.created.count(obj) == 1
    build_ctx.remove_created()
    assert "x" not in bpy.data.objects and "m" not in bpy.data.meshes
