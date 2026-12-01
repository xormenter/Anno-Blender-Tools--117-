"""Round trips Element -> AnnoElementData -> Element."""

from __future__ import annotations

import time
from types import SimpleNamespace
from typing import Any

from mapping_helpers import make_extract_ctx, new_data

from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.element_store import load_element, store_element
from anno117_tools.core.domain.element import ChildList, Element, ElementRef, FieldValue, RawFragment
from anno117_tools.core.schema.field_spec import FieldKind
from anno117_tools.core.validation.issue import Severity

BIG = 2**40
RAW = bytes(range(0, 40)) + b"\\<x>\xff\r\n"


def _rt(element: Element, ctx: BuildContext, skip: tuple[str, ...] = ()) -> Element:
    obj = new_data(ctx)
    store_element(element, obj.anno.element, ctx, skip)
    ctx.resolve_refs()
    return load_element(obj.anno.element, make_extract_ctx(ctx))


def test_all_field_kinds(build_ctx: BuildContext) -> None:
    element = Element(
        spec="UNKNOWN_SPEC",
        uid="u0",
        fields=(
            FieldValue("Int", 5),
            FieldValue("Big", BIG, ("0x",)),
            FieldValue("Neg", -BIG),
            FieldValue("F", 0.5, ("5e-01",)),
            FieldValue("S", "caf\xe9\\x\n"),
            FieldValue("Vec", (1.0, None, 3.0), (None, None, "3.0")),
            FieldValue("Bin", RAW),
            FieldValue("Empty", ""),
        ),
        raw=(RawFragment(RAW), RawFragment(b"")),
        order=("Int", "~0", "Big", "Neg", "F", "S", "Vec", "Bin", "~1", "Empty"),
        text="a\x00b",
    )
    assert _rt(element, build_ctx) == element


def test_declared_kinds_kept(build_ctx: BuildContext) -> None:
    declared = {"P": FieldKind.PATH, "H": FieldKind.HEADING, "B": FieldKind.BOOL}
    fields = [SimpleNamespace(key=k, kind=v) for k, v in declared.items()]
    build_ctx.registry = SimpleNamespace(spec=lambda name: SimpleNamespace(fields=fields))  # type: ignore[assignment]
    element = Element(
        "X",
        "m",
        fields=(FieldValue("P", "data/a.rdm"), FieldValue("H", "Common"), FieldValue("B", 1)),
        order=("P", "H", "B"),
    )
    obj = new_data(build_ctx)
    store_element(element, obj.anno.element, build_ctx)
    kinds_stored = {f.name: f.kind for f in obj.anno.element.fields}
    assert kinds_stored == {"P": "PATH", "H": "HEADING", "B": "BOOL"}
    assert load_element(obj.anno.element, make_extract_ctx(build_ctx)) == element


def test_nested_three_levels_and_empty_list(build_ctx: BuildContext) -> None:
    leaf = Element("C", "c", fields=(FieldValue("v", 1),), order=("v",))
    mid = Element("B", "b", lists=(ChildList("Leaves", (leaf, leaf.__class__("C", "c2"))),), order=("Leaves", "Gone"))
    mid = Element(
        "B", "b", lists=(ChildList("Leaves", mid.lists[0].items), ChildList("Gone", ())), order=("Leaves", "Gone")
    )
    top = Element(
        "A",
        "a",
        lists=(ChildList("Mids", (mid, Element("B", "b2"))), ChildList("Other", ()), ChildList("Direct", (leaf,))),
        order=("Mids", "Other", "Direct"),
    )
    assert _rt(top, build_ctx) == top


def test_skipped_list_keeps_order_and_is_empty(build_ctx: BuildContext) -> None:
    child = Element("MODEL", "c")
    element = Element(
        "ASSET_ROOT",
        "r",
        fields=(FieldValue("Name", "x"),),
        lists=(ChildList("Models", (child,)), ChildList("Seq", (Element("S", "s"),))),
        order=("Name", "Models", "Seq"),
    )
    loaded = _rt(element, build_ctx, skip=("Models",))
    assert loaded.order == element.order
    assert loaded.items("Seq") == element.items("Seq")
    assert loaded.items("Models") == ()


def test_refs_resolved_after_resolve_refs(build_ctx: BuildContext) -> None:
    target = new_data(build_ctx, "target")
    target.anno.element.uid = "T"
    build_ctx.objects_by_uid["T"] = target
    element = Element(
        "A",
        "a",
        fields=(
            FieldValue("ModelID", ElementRef(target_uid="T")),
            FieldValue("Idx", ElementRef(unresolved_index=9)),
            FieldValue("Nm", ElementRef(unresolved_name="dummy")),
            FieldValue("Gone", ElementRef(target_uid="missing")),
        ),
        order=("ModelID", "Idx", "Nm", "Gone"),
    )
    loaded = _rt(element, build_ctx)
    assert loaded.value("ModelID") == ElementRef(target_uid="T")
    assert loaded.value("Idx") == ElementRef(unresolved_index=9)
    assert loaded.value("Nm") == ElementRef(unresolved_name="dummy")
    assert loaded.value("Gone") == ElementRef(unresolved_index=0)
    assert [i.code for i in build_ctx.issues] == ["ref.dangling_build"]
    assert build_ctx.issues[0].severity is Severity.WARNING


def test_deleted_target_gives_empty_ref(build_ctx: BuildContext) -> None:
    target = new_data(build_ctx, "target")
    target.anno.element.uid = "T"
    build_ctx.objects_by_uid["T"] = target
    holder = new_data(build_ctx)
    store_element(
        Element("A", "a", fields=(FieldValue("R", ElementRef(target_uid="T")),)), holder.anno.element, build_ctx
    )
    build_ctx.resolve_refs()
    import bpy

    bpy.data.objects.remove(target)
    loaded = load_element(holder.anno.element, make_extract_ctx(build_ctx))
    assert loaded.value("R") == ElementRef()


def test_restore_clears_previous_content(build_ctx: BuildContext) -> None:
    obj = new_data(build_ctx)
    store_element(
        Element("A", "a", fields=(FieldValue("x", 1),), raw=(RawFragment(b"q"),), text="t"), obj.anno.element, build_ctx
    )
    store_element(Element("B", "b"), obj.anno.element, build_ctx)
    assert load_element(obj.anno.element, make_extract_ctx(build_ctx)) == Element("B", "b")


def test_store_300_elements_fast(build_ctx: BuildContext) -> None:
    objs = [new_data(build_ctx, f"o{i}") for i in range(300)]
    element = Element(
        "MODEL", "m", fields=(FieldValue("Name", "x"), FieldValue("P", (1.0, 2.0, 3.0))), order=("Name", "P")
    )

    def timed(batch: list[Any]) -> float:
        start = time.perf_counter()
        for obj in batch:
            store_element(element, obj.anno.element, build_ctx)
        return time.perf_counter() - start

    small, large = timed(objs[:30]), timed(objs)
    # linear: 10x the objects should cost about 10x; a generous factor keeps this stable on slow machines
    assert large < max(small, 0.005) * 30, f"30 stores {small:.4f}s, 300 stores {large:.4f}s"
