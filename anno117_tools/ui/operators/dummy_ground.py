"""Operators that put feedback dummies on the ground and set their height adaptation from the surface below."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import bpy
from bpy.props import BoolProperty
from mathutils import Vector

from ...bridge import kinds
from ...bridge.properties.field_access import find_field, get_scalar, set_scalar
from ...core.domain.dummy_height import (
    HEIGHT_MODE_FIELD,
    HEIGHT_MODE_FIXABLE,
    mode_for_surface,
    surface_adapts,
)
from ...core.schema.field_spec import FieldKind
from ..menus.menu_item import MenuItem
from ..panels.panel_helpers import find_asset_root
from .context_helpers import target_asset

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 30
RAY_LIFT = 0.02  # start slightly above the dummy so one standing exactly on a surface still hits it
MAX_SKIPS = 32  # non-ground hits (info shapes, decals) a ray may pass through
_SKIP_KINDS = frozenset({*kinds.INFO_KINDS, kinds.DECAL})
_DUMMY_KINDS = (kinds.DUMMY, kinds.DUMMY_GROUP)
_DOWN = Vector((0.0, 0.0, -1.0))
_MATERIAL_FLAG = "ADJUST_TO_TERRAIN_HEIGHT"
_PART_FLAG = "AdaptTerrainHeight"


@dataclass(frozen=True, slots=True)
class GroundHit:
    """The ground below a dummy: hit point and the surface's terrain adaptation."""

    z: float
    adapts: bool


def _flag(fields: Any, key: str) -> int | None:
    item = find_field(fields, key)
    return None if item is None else int(item.int_value)


def _material_flag(obj: bpy.types.Object, face_index: int, depsgraph: Any) -> int | None:
    try:
        # a linked (instanced) source object may not be evaluable on its own: fall back to its mesh data
        try:
            mesh = obj.evaluated_get(depsgraph).data
        except (ValueError, RuntimeError):
            mesh = obj.data
        slot = int(mesh.polygons[face_index].material_index)
        mat = obj.material_slots[slot].material
    except (IndexError, AttributeError, RuntimeError):
        return None
    if mat is None or not mat.anno.element.spec:
        return None
    return _flag(mat.anno.element.fields, _MATERIAL_FLAG)


def _part_flag(obj: bpy.types.Object) -> int | None:
    current: bpy.types.Object | None = obj
    for _ in range(256):
        if current is None or str(current.anno.kind) == kinds.ASSET:
            return None
        flag = _flag(current.anno.element.fields, _PART_FLAG)
        if flag is not None:
            return flag
        current = current.parent
    return None


def _is_ground(obj: bpy.types.Object, root: bpy.types.Object) -> bool:
    """A mesh of ``root`` or of a linked sub-file: ``ray_cast`` reports an instanced collection's source object, which
    sits in the cache library and has no parent chain to ``root``."""
    return find_asset_root(obj) == root or obj.library is not None


def ground_below(
    context: bpy.types.Context, depsgraph: Any, root: bpy.types.Object, origin: Vector
) -> GroundHit | None:
    """The asset mesh straight below ``origin`` (info shapes and decals are passed through); None if none."""
    pos = Vector(origin) + Vector((0.0, 0.0, RAY_LIFT))
    for _ in range(MAX_SKIPS):
        hit, location, _normal, index, obj, _matrix = context.scene.ray_cast(depsgraph, pos, _DOWN)
        if not hit:
            return None
        if obj.type == "MESH" and _is_ground(obj, root) and str(obj.anno.kind) not in _SKIP_KINDS:
            adapts = surface_adapts(_material_flag(obj, index, depsgraph), _part_flag(obj))
            return GroundHit(float(location.z), adapts)
        pos = location + _DOWN * 1e-4
    return None


def target_dummies(context: bpy.types.Context, root: bpy.types.Object) -> list[bpy.types.Object]:
    """The selected dummies of ``root``; when none is selected those of the active dummy group, else all."""
    every = [o for o in root.children_recursive if str(o.anno.kind) == kinds.DUMMY]
    chosen = [o for o in every if o.select_get()]
    if chosen:
        return chosen
    active = context.active_object
    if active is not None and str(active.anno.kind) == kinds.DUMMY_GROUP:
        return [o for o in active.children_recursive if str(o.anno.kind) == kinds.DUMMY] or every
    return every


class _DummyGroundOperator(bpy.types.Operator):
    """Base: raycast every target dummy down and apply ``place`` and/or ``adapt``."""

    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012
    place = False
    adapt = False

    def wants_adapt(self) -> bool:
        return self.adapt

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        root = target_asset(context)
        if root is None:
            cls.poll_message_set("Select an Anno asset first")
            return False
        return any(str(o.anno.kind) == kinds.DUMMY for o in root.children_recursive)

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            root = target_asset(context)
            assert root is not None
            return self._run(context, root)
        except Exception:
            log.exception("%s failed", self.bl_idname)
            self.report({"ERROR"}, "Could not process the dummies (see log)")
            return {"CANCELLED"}

    def _run(self, context: bpy.types.Context, root: bpy.types.Object) -> set[str]:
        depsgraph = context.evaluated_depsgraph_get()
        terrain_z = float(root.matrix_world.translation.z)
        adapt = self.wants_adapt()
        moved = changed = on_terrain = skipped = 0
        for dummy in target_dummies(context, root):
            origin = dummy.matrix_world.translation
            ground = ground_below(context, depsgraph, root, origin)
            if ground is None:
                on_terrain += 1
            if self.place:
                z = terrain_z if ground is None else ground.z
                if abs(z - origin.z) > 1e-5:
                    matrix = dummy.matrix_world.copy()
                    matrix.translation.z = z
                    dummy.matrix_world = matrix
                    moved += 1
            if adapt:
                fields = dummy.anno.element.fields
                current = get_scalar(fields, HEIGHT_MODE_FIELD)
                if current is not None and int(current) not in HEIGHT_MODE_FIXABLE:
                    skipped += 1
                    continue
                mode = mode_for_surface(None if ground is None else ground.adapts)
                if current != mode:
                    set_scalar(fields, HEIGHT_MODE_FIELD, FieldKind.INT, mode)
                    changed += 1
        parts = []
        if self.place:
            parts.append(f"{moved} moved")
        if adapt:
            parts.append(f"{changed} adaptation changed")
            if skipped:
                parts.append(f"{skipped} with other modes left alone")
        if on_terrain:
            parts.append(f"{on_terrain} over bare terrain")
        self.report({"INFO"}, "Dummies: " + ", ".join(parts))
        return {"FINISHED"}


class ANNO_OT_dummies_to_ground(_DummyGroundOperator):
    bl_idname = "anno.dummies_to_ground"
    bl_label = "Place Dummies on Ground"
    bl_description = (
        "Drop the selected dummies (else the active group's, else all) onto the asset's mesh below them, "
        "or onto the terrain plane when nothing is there"
    )
    place = True

    fix_adaptation: BoolProperty(  # type: ignore[valid-type]
        name="Fix Height Adaptation", default=True, description="Also set the height adaptation from the surface"
    )

    def wants_adapt(self) -> bool:
        return bool(self.fix_adaptation)


class ANNO_OT_dummies_fix_adaptation(_DummyGroundOperator):
    bl_idname = "anno.dummies_fix_adaptation"
    bl_label = "Fix Dummy Height Adaptation"
    bl_description = (
        "Set the selected dummies (else the active group's, else all) to adapt to the terrain height only when "
        "the surface below them does"
    )
    adapt = True


MENU_ITEMS = (
    MenuItem("OBJECT_CONTEXT", "anno.dummies_to_ground", "Dummies to Ground", "SNAP_FACE", 45, _DUMMY_KINDS),
    MenuItem("OBJECT_CONTEXT", "anno.dummies_fix_adaptation", "Fix Adaptation", "MOD_SMOOTH", 46, _DUMMY_KINDS),
)
BPY_CLASSES = (ANNO_OT_dummies_to_ground, ANNO_OT_dummies_fix_adaptation)
