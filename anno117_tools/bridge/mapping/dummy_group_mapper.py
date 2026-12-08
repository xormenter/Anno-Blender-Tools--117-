"""DummyGroupMapper: fc dummy groups and the DummyRoot become PLAIN_AXES Empties at identity."""

from __future__ import annotations

from typing import TYPE_CHECKING

import bpy

from ...core.domain.element import Element
from ...core.infra.text_escape import escape_text
from .. import kinds
from .transform_locks import lock_transform

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext


class DummyGroupMapper:
    """Holds a group element; its sub-groups and dummies are child objects."""

    kind: str = kinds.DUMMY_GROUP
    spec_names: tuple[str, ...] = ("FC_DummyGroup", "FC_DummyRoot")
    native_fields: frozenset[str] = frozenset()
    object_lists: tuple[str, ...] = ("Groups", "Dummies")

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        name = element.value("Name")
        if isinstance(name, str) and name:
            base = escape_text(name)
        else:
            base = "DummyRoot" if element.spec == "FC_DummyRoot" else "Group"
        obj = bpy.data.objects.new(ctx.unique_name(base), None)
        obj.empty_display_type = "PLAIN_AXES"
        obj.empty_display_size = 0.2
        ctx.link(obj)
        obj.parent = parent
        lock_transform(obj)
        obj.anno.kind = self.kind
        ctx.store(element, obj.anno.element, skip_lists=self.object_lists)
        ctx.objects_by_uid[element.uid] = obj
        ctx.build_children(element, obj, self.object_lists)
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        element = ctx.load(obj.anno.element)
        return ctx.extract_children(obj, element, self.object_lists)


MAPPERS: tuple[DummyGroupMapper, ...] = (DummyGroupMapper(),)
