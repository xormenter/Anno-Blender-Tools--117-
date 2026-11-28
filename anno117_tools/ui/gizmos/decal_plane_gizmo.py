"""Gizmo for the active DECAL: plane outline, projection arrow and a height handle.

The decal's Extents are native-backed (object scale), so the height handle edits ``obj.scale.z``.
"""

from __future__ import annotations

import logging
import math
from typing import Any, ClassVar

import bpy
from mathutils import Matrix

from ...bridge import kinds
from ..overlays.overlay_settings import overlay_enabled

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 60
_MIN_HEIGHT = 0.001


def decal_gizmo_poll(context: Any) -> bool:
    """True when the active object is a DECAL and the toggle is on."""
    try:
        obj = context.active_object
        if obj is None or obj.anno.kind != kinds.DECAL:
            return False
        return overlay_enabled(context.scene, "show_decal_plane")
    except Exception:
        log.exception("decal gizmo poll failed")
        return False


def clamp_height(value: float) -> float:
    """Decal heights stay positive."""
    return max(_MIN_HEIGHT, float(value))


class ANNO_GGT_decal_plane(bpy.types.GizmoGroup):
    """Cage outline around the decal box plus an arrow for the projection height."""

    bl_idname = "ANNO_GGT_decal_plane"
    bl_label = "Anno decal plane"
    bl_space_type = "VIEW_3D"
    bl_region_type = "WINDOW"
    bl_options: ClassVar[set[str]] = {"3D", "PERSISTENT"}

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Only for the active DECAL."""
        return decal_gizmo_poll(context)

    def setup(self, context: Any) -> None:
        """Create the outline cage (not editable) and the height arrow."""
        try:
            outline = self.gizmos.new("GIZMO_GT_cage_3d")
            outline.draw_style = "BOX"
            outline.color = (1.0, 0.7, 0.2)
            outline.alpha = 0.6
            outline.hide_select = True
            outline.dimensions = (2.0, 2.0, 2.0)
            self.outline = outline
            arrow = self.gizmos.new("GIZMO_GT_arrow_3d")
            arrow.color = (1.0, 0.7, 0.2)
            arrow.alpha = 0.8
            arrow.color_highlight = (1.0, 1.0, 1.0)
            arrow.alpha_highlight = 1.0
            arrow.target_set_handler("offset", get=self._get_height, set=self._set_height)
            self.arrow = arrow
        except Exception:
            log.exception("decal gizmo setup failed")

    def refresh(self, context: Any) -> None:
        """Follow the active decal; the arrow points along the projection direction (local -Z)."""
        try:
            obj = context.active_object
            base = obj.matrix_world.normalized()
            sx, sy, sz = obj.scale
            self.outline.matrix_basis = base @ Matrix.Diagonal((sx, sy, sz, 1.0))
            self.arrow.matrix_basis = base @ Matrix.Rotation(math.pi, 4, "X")
        except Exception:
            log.exception("decal gizmo refresh failed")

    def _get_height(self) -> float:
        try:
            return float(bpy.context.active_object.scale[2])
        except Exception:
            log.exception("decal gizmo read failed")
            return 1.0

    def _set_height(self, value: float) -> None:
        try:
            bpy.context.active_object.scale[2] = clamp_height(value)
        except Exception:
            log.exception("decal gizmo write failed")


BPY_CLASSES = (ANNO_GGT_decal_plane,)
