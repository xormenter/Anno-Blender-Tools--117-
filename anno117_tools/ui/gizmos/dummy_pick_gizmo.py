"""Click handles on feedback dummies: a screen-sized dot at every unselected dummy that selects it when clicked.

The dummy Empties are only a few thin lines, so they are hard to hit; the dot keeps the same size at every zoom level.
Selected dummies get none, so the dot never gets in the way of Blender's transform tools.
"""

from __future__ import annotations

import logging
from typing import Any, ClassVar

import bpy
from bpy.props import StringProperty
from mathutils import Matrix

from ...bridge import kinds
from ..overlays.overlay_settings import overlay_enabled

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 60
HANDLE_SIZE = 0.14  # radius as a fraction of the preferences gizmo size (75 px), so about 10 px


def pickable_dummies(context: Any) -> list[Any]:
    """The visible, selectable and not yet selected dummies."""
    return [
        obj
        for obj in context.visible_objects
        if str(obj.anno.kind) == kinds.DUMMY and not obj.hide_select and not obj.select_get()
    ]


def dummy_pick_poll(context: Any) -> bool:
    """True in object mode when the toggle is on."""
    try:
        return context.mode == "OBJECT" and overlay_enabled(context.scene, "show_dummy_pick_handles")
    except Exception:
        log.exception("dummy pick gizmo poll failed")
        return False


class ANNO_OT_select_dummy(bpy.types.Operator):
    bl_idname = "anno.select_dummy"
    bl_label = "Select Dummy"
    bl_description = "Select this feedback dummy (Shift extends the selection)"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    target: StringProperty(name="Object", default="", description="Name of the dummy object to select")  # type: ignore[valid-type]
    extend: bpy.props.BoolProperty(name="Extend", default=False, options={"SKIP_SAVE"})  # type: ignore[valid-type]

    def invoke(self, context: bpy.types.Context, event: Any) -> set[str]:
        self.extend = bool(event.shift)
        return self.execute(context)

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            obj = context.view_layer.objects.get(self.target)
            if obj is None:
                self.report({"WARNING"}, "Dummy not found")
                return {"CANCELLED"}
            if not self.extend:
                for other in list(context.selected_objects):
                    other.select_set(False)
            obj.select_set(True)
            context.view_layer.objects.active = obj
            return {"FINISHED"}
        except Exception:
            log.exception("%s failed", self.bl_idname)
            self.report({"ERROR"}, f"{self.bl_label} failed (see log)")
            return {"CANCELLED"}


class ANNO_GGT_dummy_pick(bpy.types.GizmoGroup):
    """One button gizmo per pickable dummy."""

    bl_idname = "ANNO_GGT_dummy_pick"
    bl_label = "Anno dummy click handles"
    bl_space_type = "VIEW_3D"
    bl_region_type = "WINDOW"
    bl_options: ClassVar[set[str]] = {"3D", "PERSISTENT"}

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Only in object mode with the toggle on."""
        return dummy_pick_poll(context)

    def setup(self, context: Any) -> None:
        """Create the handles."""
        self.refresh(context)

    def refresh(self, context: Any) -> None:
        """Rebuild the handles for the current set of pickable dummies."""
        try:
            self.gizmos.clear()
            for obj in pickable_dummies(context):
                gizmo = self.gizmos.new("GIZMO_GT_button_2d")
                gizmo.icon = "DOT"
                gizmo.draw_options = {"BACKDROP", "OUTLINE"}
                gizmo.scale_basis = HANDLE_SIZE
                gizmo.color = (0.05, 0.05, 0.05)
                gizmo.alpha = 0.5
                gizmo.color_highlight = (0.3, 0.8, 1.0)
                gizmo.alpha_highlight = 0.9
                gizmo.matrix_basis = Matrix.Translation(obj.matrix_world.translation)
                gizmo.target_set_operator(ANNO_OT_select_dummy.bl_idname).target = obj.name
        except Exception:
            log.exception("dummy pick gizmo refresh failed")


BPY_CLASSES = (ANNO_OT_select_dummy, ANNO_GGT_dummy_pick)
