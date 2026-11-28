"""ModelMapper: MODEL parts as mesh objects with materials and LODs (T26)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import bpy

from ...core.domain.element import Element
from .. import kinds
from ..materials.material_builder import MaterialBuilder
from .material_slots import build_material_slots, extract_material_slots
from .model_mesh_flow import build_model_object, export_model_mesh
from .part_mapper import asset_root_of
from .transform_binding import apply_transform, extract_transform

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext


class ModelMapper:
    """rdm -> mesh object (one Mesh per rdm), Materials -> object-linked slots, LODs listed in ``anno.model``."""

    kind: str = kinds.MODEL
    spec_names: tuple[str, ...] = ("MODEL",)
    native_fields: frozenset[str] = frozenset({"AABBMin", "AABBMax"})
    object_lists: tuple[str, ...] = ()
    default_name: str = "MODEL"

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        obj = build_model_object(element, parent, ctx, self.kind, self.default_name)
        ctx.store(element, obj.anno.element, skip_lists=("Materials",))
        apply_transform(obj, element, asset_root_of(parent), ctx)
        build_material_slots(obj, element, ctx, MaterialBuilder())
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        element = ctx.load(obj.anno.element)
        element = extract_transform(obj, element, asset_root_of(obj), ctx)
        element = export_model_mesh(obj, element, ctx)
        return extract_material_slots(obj, element, ctx, MaterialBuilder())


MAPPERS: tuple[ModelMapper, ...] = (ModelMapper(),)
