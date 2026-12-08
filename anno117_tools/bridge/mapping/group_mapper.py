"""GenericGroupMapper: lossless fallback for IFO_FILE / FC_FILE roots until the dedicated mappers exist."""

from __future__ import annotations

from typing import TYPE_CHECKING

import bpy

from ...core.domain.element import Element
from .. import kinds
from .transform_locks import lock_transform

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext


class GenericGroupMapper:
    """One Empty holding the whole root element (no object lists)."""

    kind: str = kinds.INFO_GROUP
    spec_names: tuple[str, ...] = ("*GROUP*",)
    native_fields: frozenset[str] = frozenset()
    object_lists: tuple[str, ...] = ()

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        feedback = element.spec == "FC_FILE"
        obj = bpy.data.objects.new(ctx.unique_name("Feedback" if feedback else "Info"), None)
        obj.empty_display_type = "PLAIN_AXES"
        ctx.link(obj)
        obj.parent = parent
        lock_transform(obj)
        obj.anno.kind = kinds.FEEDBACK_GROUP if feedback else kinds.INFO_GROUP
        ctx.store(element, obj.anno.element)
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        return ctx.load(obj.anno.element)


MAPPERS: tuple[GenericGroupMapper, ...] = (GenericGroupMapper(),)
