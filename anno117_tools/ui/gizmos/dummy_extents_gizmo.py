"""Box gizmo for the active DUMMY: its fc ``Extents`` field (half sizes in Anno axes) with scale handles."""

from __future__ import annotations

import logging
from typing import Any, ClassVar

import bpy
from mathutils import Matrix

from ...bridge import kinds
from ...bridge.properties.field_access import get_vector, set_vector
from ..overlays.overlay_settings import overlay_enabled

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 60
EXTENTS_KEY = "Extents"
_MIN_HALF = 0.001


def blender_half_sizes(extents: tuple[float | None, ...] | None) -> tuple[float, float, float]:
    """Half sizes in Blender axes from Anno ``Extents`` (Anno x, y, z -> Blender x, z, y). Missing -> 1."""
    comps = [1.0 if c is None else abs(float(c)) for c in (extents or ())[:3]]
    comps += [1.0] * (3 - len(comps))
    return comps[0], comps[2], comps[1]


def scaled_extents(
    extents: tuple[float | None, ...] | None, factors: tuple[float, float, float]
) -> tuple[float | None, ...]:
    """Anno ``Extents`` after scaling by the Blender-axis ``factors`` (x, y, z); extra components are kept."""
    old = list(extents or (1.0, 1.0, 1.0))
    while len(old) < 3:
        old.append(1.0)
    fx, fy, fz = factors
    for index, factor in ((0, fx), (1, fz), (2, fy)):  # Anno y <- Blender z, Anno z <- Blender y
        value = old[index]
        old[index] = max(_MIN_HALF, (1.0 if value is None else abs(float(value))) * factor)
    return tuple(old)


def dummy_gizmo_poll(context: Any) -> bool:
    """True when the active object is a DUMMY and the toggle is on."""
    try:
        obj = context.active_object
        if obj is None or obj.anno.kind != kinds.DUMMY:
            return False
        return overlay_enabled(context.scene, "show_dummy_extents")
    except Exception:
        log.exception("dummy extents gizmo poll failed")
        return False


class ANNO_GGT_dummy_extents(bpy.types.GizmoGroup):
    """Cage gizmo whose scale handles write the Extents field."""

    bl_idname = "ANNO_GGT_dummy_extents"
    bl_label = "Anno dummy extents"
    bl_space_type = "VIEW_3D"
    bl_region_type = "WINDOW"
    bl_options: ClassVar[set[str]] = {"3D", "PERSISTENT"}

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Only for the active DUMMY."""
        return dummy_gizmo_poll(context)

    def setup(self, context: Any) -> None:
        """Create the cage gizmo; its matrix target writes the field."""
        try:
            gizmo = self.gizmos.new("GIZMO_GT_cage_3d")
            gizmo.draw_style = "BOX"
            gizmo.color = (0.3, 0.8, 1.0)
            gizmo.alpha = 0.6
            gizmo.color_highlight = (1.0, 1.0, 1.0)
            gizmo.alpha_highlight = 1.0
            gizmo.target_set_handler("matrix", get=self._get_matrix, set=self._set_matrix)
            self.cage = gizmo
        except Exception:
            log.exception("dummy extents gizmo setup failed")

    def refresh(self, context: Any) -> None:
        """Place the cage on the active dummy and size it from the field."""
        try:
            obj = context.active_object
            gizmo = self.cage
            gizmo.matrix_basis = obj.matrix_world.normalized()
            hx, hy, hz = blender_half_sizes(get_vector(obj.anno.element.fields, EXTENTS_KEY))
            gizmo.dimensions = (2.0 * hx, 2.0 * hy, 2.0 * hz)
        except Exception:
            log.exception("dummy extents gizmo refresh failed")

    def _get_matrix(self) -> Matrix:
        return Matrix.Identity(4)

    def _set_matrix(self, value: Any) -> None:
        try:
            obj = bpy.context.active_object
            fields = obj.anno.element.fields
            matrix = Matrix(value)
            factors = (abs(matrix[0][0]), abs(matrix[1][1]), abs(matrix[2][2]))
            set_vector(fields, EXTENTS_KEY, scaled_extents(get_vector(fields, EXTENTS_KEY), factors))
        except Exception:
            log.exception("dummy extents gizmo write failed")


BPY_CLASSES = (ANNO_GGT_dummy_extents,)
