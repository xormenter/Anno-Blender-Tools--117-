"""PartMapper: fallback for every part spec without a dedicated mapper (kind PART)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import bpy

from ...core.domain.element import Element
from .. import kinds
from .transform_binding import apply_transform, extract_transform

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext


def asset_root_of(obj: bpy.types.Object) -> bpy.types.Object:
    """The ASSET root above ``obj`` (the topmost ancestor if none is an ASSET)."""
    current: bpy.types.Object | None = obj
    top = obj
    while current is not None:
        if current.anno.kind == kinds.ASSET:
            return current
        top = current
        current = current.parent
    return top


class PartMapper:
    """Holds the element of an unmapped part in an Empty so indices and data survive."""

    kind: str = kinds.PART
    spec_names: tuple[str, ...] = ("*PART*",)
    native_fields: frozenset[str] = frozenset()
    object_lists: tuple[str, ...] = ()

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        name = element.value("Name")
        base = name if isinstance(name, str) and name else element.spec
        obj = bpy.data.objects.new(ctx.unique_name(base), None)
        obj.empty_display_type = "CUBE"
        obj.empty_display_size = 0.25
        ctx.link(obj)
        obj.parent = parent
        obj.anno.kind = self.kind
        ctx.store(element, obj.anno.element)
        apply_transform(obj, element, asset_root_of(parent), ctx)
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        element = ctx.load(obj.anno.element)
        return extract_transform(obj, element, asset_root_of(obj), ctx)


MAPPERS: tuple[PartMapper, ...] = (PartMapper(),)
