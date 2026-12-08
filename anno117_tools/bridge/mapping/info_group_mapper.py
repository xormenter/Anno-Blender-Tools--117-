"""InfoGroupMapper: the Info Empty holding the IFO_FILE root; boxes, polygons, heightmap become children."""

from __future__ import annotations

from typing import TYPE_CHECKING

import bpy

from ...core.domain.element import Element
from .. import kinds
from .transform_locks import lock_transform

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext

INFO_OBJECT_LISTS: tuple[str, ...] = (
    "BoundingBox",
    "MeshBoundingBox",
    "IntersectBox",
    "Dummy",
    "HitBox",
    "BuildBlocker",
    "WaterBlocker",
    "FeedbackBlocker",
    "PriorityFeedbackBlocker",
    "UnevenBlocker",
    "QuayArea",
    "FeedbackArea",
    "MeshHeightmap",
)


class InfoGroupMapper:
    """One Empty "Info" (kind INFO_GROUP); everything unmapped stays on its element."""

    kind: str = kinds.INFO_GROUP
    spec_names: tuple[str, ...] = ("IFO_FILE",)
    native_fields: frozenset[str] = frozenset()
    object_lists: tuple[str, ...] = INFO_OBJECT_LISTS

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        obj = bpy.data.objects.new(ctx.unique_name("Info"), None)
        obj.empty_display_type = "PLAIN_AXES"
        ctx.link(obj)
        obj.parent = parent
        lock_transform(obj)
        obj.anno.kind = self.kind
        lists = tuple(key for key in self.object_lists if element.has_list(key))
        ctx.store(element, obj.anno.element, skip_lists=lists)
        ctx.build_children(element, obj, lists)
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        element = ctx.load(obj.anno.element)
        return ctx.extract_children(obj, element, self.object_lists)


MAPPERS: tuple[InfoGroupMapper, ...] = (InfoGroupMapper(),)
