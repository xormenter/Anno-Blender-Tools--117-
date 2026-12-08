"""FeedbackGroupMapper: the Feedback Empty holding FC_FILE; the DummyRoot tree becomes child objects."""

from __future__ import annotations

import dataclasses
import re
from typing import TYPE_CHECKING

import bpy

from ...core.domain.element import Element, ElementRef, FieldValue, RawFragment
from ...core.schema.field_spec import FieldKind
from .. import kinds
from .feedback_spline_mapper import build_splines, extract_splines
from .transform_locks import lock_transform

if TYPE_CHECKING:
    from ...core.schema.schema_registry import SchemaRegistry
    from .build_context import BuildContext
    from .extract_context import ExtractContext

_DUMMY_SPECS = ("FC_Dummy", "FC_DummyGroup")


def _walk(element: Element) -> list[Element]:
    out = [element]
    for child_list in element.lists:
        for item in child_list.items:
            out.extend(_walk(item))
    return out


def _int_value(element: Element, key: str) -> int | None:
    value = element.value(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _rewrite(element: Element, ids: dict[str, int], registry: SchemaRegistry) -> Element:
    """Recursively update raw ``<XId>n</XId>`` repeats of NAME_REF id fields to the target's Id."""
    raw = element.raw
    if raw and registry.has_spec(element.spec):
        wanted: dict[str, int] = {}
        for fspec in registry.spec(element.spec).fields:
            if fspec.kind is FieldKind.NAME_REF and fspec.ref_id_field:
                ref = element.value(fspec.key)
                if isinstance(ref, ElementRef) and ref.target_uid in ids:
                    wanted[fspec.ref_id_field] = ids[ref.target_uid]
        if wanted:
            fixed: list[RawFragment] = []
            for fragment in raw:
                data = fragment.data
                for key, value in wanted.items():
                    data = re.sub(
                        rb"^(<%b>)-?\d+(</%b>)" % (key.encode(), key.encode()),
                        lambda m, v=value: m.group(1) + str(v).encode() + m.group(2),  # type: ignore[misc]
                        data,
                    )
                fixed.append(fragment if data == fragment.data else RawFragment(data))
            element = dataclasses.replace(element, raw=tuple(fixed))
    lists = tuple(
        dataclasses.replace(cl, items=tuple(_rewrite(i, ids, registry) for i in cl.items)) for cl in element.lists
    )
    return dataclasses.replace(element, lists=lists)


class FeedbackGroupMapper:
    """IdCounter, SplineData, FeedbackDefinition, ActorNames stay typed on the Feedback element."""

    kind: str = kinds.FEEDBACK_GROUP
    spec_names: tuple[str, ...] = ("FC_FILE",)
    native_fields: frozenset[str] = frozenset()
    object_lists: tuple[str, ...] = ("DummyRoot",)

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        obj = bpy.data.objects.new(ctx.unique_name("Feedback"), None)
        obj.empty_display_type = "PLAIN_AXES"
        ctx.link(obj)
        obj.parent = parent
        lock_transform(obj)
        obj.anno.kind = self.kind
        element = build_splines(element, obj, ctx)  # SplineData becomes curves; the blob is emptied
        ctx.store(element, obj.anno.element, skip_lists=self.object_lists)
        ctx.objects_by_uid[element.uid] = obj
        ctx.build_children(element, obj, self.object_lists)
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        element = ctx.load(obj.anno.element)
        element = ctx.extract_children(obj, element, self.object_lists)
        element = extract_splines(obj, element, ctx)
        dummies = [e for e in _walk(element) if e.spec in _DUMMY_SPECS]
        counter = _int_value(element, "IdCounter")
        found = [i for i in (_int_value(d, "Id") for d in dummies if d.spec == "FC_Dummy") if i is not None]
        if counter is not None and found and max(found) > counter:
            element = element.with_field(FieldValue("IdCounter", max(found)))
        ids = {d.uid: i for d in dummies if (i := _int_value(d, "Id")) is not None}
        return _rewrite(element, ids, ctx.registry) if ids else element


MAPPERS: tuple[FeedbackGroupMapper, ...] = (FeedbackGroupMapper(),)
