"""InfoBoxMapper: ifo boxes as cube Empties (position, rotation, extents = half-sizes)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import bpy
from mathutils import Matrix, Quaternion, Vector

from ...core.domain.element import Element, FieldValue
from ...core.geometry.coordinate_system import rotation_to_anno, rotation_to_blender
from .. import kinds
from .info_colors import color_for
from .part_mapper import asset_root_of

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext

TOL = 1e-5
STASH_PROP = "anno_box_vectors"
_NATIVE = ("Position", "Rotation", "Extents")
_NAMES = (("xf", "yf", "zf", "wf"), ("x", "y", "z", "w"))


def vector_slots(element: Element, key: str, count: int, comps: tuple[str, ...]) -> tuple[int, ...]:
    """Indices into the stored vector of ``key`` that carry its components (xf.. preferred over x..)."""
    value = element.value(key)
    chosen = _NAMES[0]
    if isinstance(value, tuple):
        for names in _NAMES:
            idx = [comps.index(n) for n in names[:count] if n in comps]
            if len(idx) == count and any(i < len(value) and value[i] is not None for i in idx):
                chosen = names
                break
    return tuple(comps.index(n) if n in comps else i for i, n in enumerate(chosen[:count]))


def read_vector(element: Element, key: str, comps: tuple[str, ...], default: tuple[float, ...]) -> tuple[float, ...]:
    """Components of ``key`` (absent components -> default)."""
    value = element.value(key)
    slots = vector_slots(element, key, len(default), comps)
    out = list(default)
    if isinstance(value, tuple):
        for i, slot in enumerate(slots):
            if slot < len(value) and value[slot] is not None:
                out[i] = float(value[slot])
    return tuple(out)


def write_vector(
    element: Element, key: str, comps: tuple[str, ...], new: tuple[float, ...], default: tuple[float, ...]
) -> Element:
    """Return ``element`` with ``key`` set to ``new`` unless it already equals it (within TOL)."""
    old = read_vector(element, key, comps, default)
    if all(abs(a - b) <= TOL for a, b in zip(old, new, strict=True)):
        return element
    current = element.value(key)
    slots = vector_slots(element, key, len(new), comps)
    values: list[float | None] = list(current) if isinstance(current, tuple) else []
    values.extend([None] * (len(comps) - len(values)))
    for i, slot in enumerate(slots):
        values[slot] = float(new[i])
    return element.with_field(FieldValue(key, tuple(values)))


def components_of(ctx: BuildContext | ExtractContext, spec: str, key: str) -> tuple[str, ...]:
    """Component names of vector field ``key`` of ``spec`` (empty if unknown)."""
    for f in ctx.registry.spec(spec).fields:
        if f.key == key:
            return tuple(f.components)
    return ()


class InfoBoxMapper:
    """Empty CUBE, size 1; Anno ``Extents`` (half-sizes) become the object scale."""

    kind: str = kinds.IFO_BOX
    spec_names: tuple[str, ...] = (
        "IFO_BoundingBox",
        "IFO_MeshBoundingBox",
        "IFO_IntersectBox",
        "IFO_Dummy",
        "IFO_HitBox",
    )
    native_fields: frozenset[str] = frozenset({"Position", "Rotation", "Extents"})
    object_lists: tuple[str, ...] = ()

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        name = element.value("Name")
        obj = bpy.data.objects.new(ctx.unique_name(name if isinstance(name, str) and name else element.spec), None)
        obj.empty_display_type = "CUBE"
        obj.empty_display_size = 1.0
        obj.color = color_for(element.spec)
        ctx.link(obj)
        obj.parent = parent
        obj.anno.kind = self.kind
        stash: dict[str, list[object]] = {}
        stored = element
        for key in _NATIVE:  # AnnoFieldItem holds at most 4 components; these vectors can have 6 or 9 slots
            fv = element.field(key)
            if fv is not None:
                stash[key] = [list(fv.value) if isinstance(fv.value, tuple) else fv.value, fv.text and list(fv.text)]
                stored = stored.without_field(key)
        obj[STASH_PROP] = json.dumps(stash)
        ctx.store(stored, obj.anno.element)
        s = element.spec
        pos = read_vector(element, "Position", components_of(ctx, s, "Position"), (0.0, 0.0, 0.0))
        rot = read_vector(element, "Rotation", components_of(ctx, s, "Rotation"), (0.0, 0.0, 0.0, 1.0))
        ext = read_vector(element, "Extents", components_of(ctx, s, "Extents"), (1.0, 1.0, 1.0))
        qx, qy, qz, qw = rotation_to_blender((rot[0], rot[1], rot[2], rot[3]))
        local = Matrix.LocRotScale(
            Vector((pos[0], pos[2], pos[1])), Quaternion((qw, qx, qy, qz)), Vector((ext[0], ext[2], ext[1]))
        )
        obj.matrix_world = asset_root_of(parent).matrix_world @ local
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        element = ctx.load(obj.anno.element)
        for key, (value, text) in json.loads(str(obj.get(STASH_PROP, "{}"))).items():
            element = element.with_field(
                FieldValue(key, tuple(value) if isinstance(value, list) else value, tuple(text) if text else None)
            )
        s = element.spec
        local = asset_root_of(obj).matrix_world.inverted() @ obj.matrix_world
        loc, quat, scale = local.decompose()
        element = write_vector(
            element, "Position", components_of(ctx, s, "Position"), (loc.x, loc.z, loc.y), (0.0,) * 3
        )
        rc = components_of(ctx, s, "Rotation")
        old_rot = read_vector(element, "Rotation", rc, (0.0, 0.0, 0.0, 1.0))
        new_rot = rotation_to_anno((quat.x, quat.y, quat.z, quat.w))
        if sum(a * b for a, b in zip(old_rot, new_rot, strict=True)) < 0:
            new_rot = (-new_rot[0], -new_rot[1], -new_rot[2], -new_rot[3])
        element = write_vector(element, "Rotation", rc, new_rot, (0.0, 0.0, 0.0, 1.0))
        ec = components_of(ctx, s, "Extents")
        old_ext = read_vector(element, "Extents", ec, (1.0, 1.0, 1.0))
        new_ext = (scale.x, scale.z, scale.y)
        if all(abs(abs(a) - abs(b)) <= TOL for a, b in zip(old_ext, new_ext, strict=True)):
            return element  # same magnitude (a sign flip from matrix decomposition is not an edit)
        return write_vector(element, "Extents", ec, new_ext, (1.0, 1.0, 1.0))


MAPPERS: tuple[InfoBoxMapper, ...] = (InfoBoxMapper(),)
