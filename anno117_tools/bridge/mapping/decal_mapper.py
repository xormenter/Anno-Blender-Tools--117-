"""DecalMapper: DECAL parts as unit-plane meshes scaled by Extents (R5 G15)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import bpy
import numpy as np
from mathutils import Matrix

from ...core.domain.element import Element, FieldValue
from ...core.geometry.coordinate_system import transform_to_blender_matrix
from .. import kinds
from ..materials.material_builder import MaterialBuilder
from .decal_plane import get_unit_plane_mesh
from .material_slots import build_material_slots, extract_material_slots
from .part_mapper import asset_root_of
from .transform_binding import _driving_index, _transform_of, apply_transform, extract_transform

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext

_TOL = 1e-5


def _extents(element: Element) -> tuple[float, float, float]:
    value = element.value("Extents")
    if isinstance(value, tuple):
        c = [1.0 if v is None else float(v) for v in value[:3]]
        c += [1.0] * (3 - len(c))
        return (c[0], c[1], c[2])
    return (1.0, 1.0, 1.0)


def _transform_scale(element: Element) -> np.ndarray:
    """Blender-space column lengths of the driving transformer (the part that is not Extents)."""
    index = _driving_index(element)
    if index < 0:
        return np.ones(3)
    m = np.array(transform_to_blender_matrix(_transform_of(element.items("Transformer")[index])), dtype=np.float64)
    norms = np.linalg.norm(m[:3, :3], axis=0)
    return np.where(norms > 1e-12, norms, 1.0)


class DecalMapper:
    """Decal = shared +-1 plane; object scale = transformer scale * Extents (Anno x,y,z -> Blender x,z,y)."""

    kind: str = kinds.DECAL
    spec_names: tuple[str, ...] = ("DECAL",)
    native_fields: frozenset[str] = frozenset({"Extents"})
    object_lists: tuple[str, ...] = ()

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        name = element.value("Name")
        base = name if isinstance(name, str) and name else "DECAL"
        obj = bpy.data.objects.new(ctx.unique_name(base), get_unit_plane_mesh())
        ctx.link(obj)
        obj.parent = parent
        obj.anno.kind = self.kind
        ctx.store(element, obj.anno.element, skip_lists=("Materials",))
        apply_transform(obj, element, asset_root_of(parent), ctx)
        ex, ey, ez = _extents(element)
        obj.scale = (obj.scale[0] * ex, obj.scale[1] * ez, obj.scale[2] * ey)
        build_material_slots(obj, element, ctx, MaterialBuilder())
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        element = ctx.load(obj.anno.element)
        root = asset_root_of(obj)
        m = np.array(root.matrix_world.inverted() @ obj.matrix_world, dtype=np.float64)
        eb = np.linalg.norm(m[:3, :3], axis=0) / _transform_scale(element)
        new = np.array((eb[0], eb[2], eb[1]))
        if not np.allclose(new, np.array(_extents(element)), rtol=_TOL, atol=_TOL):
            element = element.with_field(FieldValue("Extents", tuple(float(np.float32(v)) for v in new)))
        saved = obj.matrix_world.copy()
        obj.matrix_world = saved @ Matrix.Diagonal((1 / eb[0], 1 / eb[1], 1 / eb[2], 1.0))
        try:
            element = extract_transform(obj, element, root, ctx)
        finally:
            obj.matrix_world = saved
        return extract_material_slots(obj, element, ctx, MaterialBuilder())


MAPPERS: tuple[DecalMapper, ...] = (DecalMapper(),)
