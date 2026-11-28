"""LightMapper: LIGHT parts as Blender point/spot lights."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import bpy

from ...core.domain.element import Element, FieldValue
from .. import kinds
from .part_mapper import asset_root_of
from .transform_binding import apply_transform, extract_transform

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext

# ASSUMPTION (unverified against the engine): Type 2 is a spot light, every other value a point light.
SPOT_TYPE = 2
_TOL = 1e-5


def _floats(element: Element, key: str, n: int, default: float) -> list[float]:
    value = element.value(key)
    out = [default] * n
    if isinstance(value, tuple):
        for i, c in enumerate(value[:n]):
            if c is not None:
                out[i] = float(c)
    return out


def _num(element: Element, key: str, default: float) -> float:
    value = element.value(key)
    return float(value) if isinstance(value, (int, float)) else default


class LightMapper:
    """Maps Diffuse (rgb) -> colour, Range -> cutoff distance, Phi -> spot size (spots only).

    Intensity is not mapped (its engine meaning is not clear from the schema); it stays in the element.
    """

    kind: str = kinds.LIGHT
    spec_names: tuple[str, ...] = ("LIGHT",)
    native_fields: frozenset[str] = frozenset({"Diffuse", "Range", "Phi"})
    object_lists: tuple[str, ...] = ()

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        spot = element.value("Type") == SPOT_TYPE
        name = element.value("Name")
        base = name if isinstance(name, str) and name else "LIGHT"
        light = bpy.data.lights.new(ctx.unique_name(base), "SPOT" if spot else "POINT")
        ctx.track(light)
        r, g, b, _a = _floats(element, "Diffuse", 4, 1.0)
        light.color = (r, g, b)
        if element.field("Range") is not None:
            light.use_custom_distance = True
            light.cutoff_distance = _num(element, "Range", 1.0)
        if spot and element.field("Phi") is not None:
            light.spot_size = min(max(_num(element, "Phi", 0.8), 0.0175), math.pi)
        obj = bpy.data.objects.new(ctx.unique_name(base), light)
        ctx.link(obj)
        obj.parent = parent
        obj.anno.kind = self.kind
        ctx.store(element, obj.anno.element)
        apply_transform(obj, element, asset_root_of(parent), ctx)
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        element = ctx.load(obj.anno.element)
        light = obj.data
        if light is not None:
            r, g, b, a = _floats(element, "Diffuse", 4, 1.0)
            if max(abs(r - light.color[0]), abs(g - light.color[1]), abs(b - light.color[2])) > _TOL:
                element = element.with_field(
                    FieldValue("Diffuse", (float(light.color[0]), float(light.color[1]), float(light.color[2]), a))
                )
            if light.use_custom_distance and abs(_num(element, "Range", 0.0) - light.cutoff_distance) > _TOL:
                element = element.with_field(FieldValue("Range", float(light.cutoff_distance)))
            if light.type == "SPOT" and abs(_num(element, "Phi", 0.0) - light.spot_size) > _TOL:
                element = element.with_field(FieldValue("Phi", float(light.spot_size)))
        return extract_transform(obj, element, asset_root_of(obj), ctx)


MAPPERS: tuple[LightMapper, ...] = (LightMapper(),)
