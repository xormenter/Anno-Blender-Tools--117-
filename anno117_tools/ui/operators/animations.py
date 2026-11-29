"""anno.add_anno_animation: the armature's active Action becomes a new ANIMATION config (14 §3.5)."""

from __future__ import annotations

import logging

import bpy

from ...bridge.animation.new_clips import add_animation
from ...bridge.properties.field_access import get_scalar
from ..panels.panel_helpers import find_asset_root

log = logging.getLogger(__name__)


def _action(context: bpy.types.Context) -> bpy.types.Action | None:
    obj = getattr(context, "active_object", None)
    data = obj.animation_data if obj is not None else None
    return data.action if data is not None else None


class ANNO_OT_add_anno_animation(bpy.types.Operator):
    bl_idname = "anno.add_anno_animation"
    bl_label = "Add as Anno Animation"
    bl_description = (
        "Create an ANIMATION config for the armature's active Action. Export samples it at 15 keys per second "
        "and writes anim/<model>_<action>.rdm"
    )
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        obj = getattr(context, "active_object", None)
        if obj is None or obj.type != "ARMATURE" or find_asset_root(obj) is None:
            cls.poll_message_set("Select the armature of an Anno model")
            return False
        if _action(context) is None:
            cls.poll_message_set("The armature has no active Action")
            return False
        return True

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            action = _action(context)
            assert action is not None
            sub = add_animation(context.active_object, action)
            self.report({"INFO"}, f"Animation {get_scalar(sub.fields, 'FileName', '')}")
            return {"FINISHED"}
        except Exception:
            log.exception("add_anno_animation failed")
            self.report({"ERROR"}, "Could not add the animation (see log)")
            return {"CANCELLED"}


BPY_CLASSES = (ANNO_OT_add_anno_animation,)
