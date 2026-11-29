"""Operators of the asset's condition state (09 §4, design note 15): set/toggle the state, add a transform, info."""

from __future__ import annotations

import logging
from typing import Any

import bpy
from bpy.props import IntProperty, StringProperty

from ...bridge.animation.preview_driver import stop_sequence
from ...bridge.mapping.condition_state import (
    active_of,
    add_state_orientation,
    apply_state,
    asset_root,
    reset_visibility,
    signed,
    unsigned,
)

log = logging.getLogger(__name__)


def _root(context: bpy.types.Context) -> Any:
    obj = getattr(context, "active_object", None)
    return asset_root(obj) if obj is not None else None


class ANNO_OT_set_active_conditions(bpy.types.Operator):
    bl_idname = "anno.set_active_conditions"
    bl_label = "Set Condition State"
    bl_description = "Show the asset in this condition state (viewport only, export keeps every state)"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    value: StringProperty(name="Mask", default="0")  # decimal text: bit 31 does not fit a signed IntProperty

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _root(context) is not None

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            _root(context).anno.asset.active_conditions = signed(int(self.value))
            return {"FINISHED"}
        except Exception:
            log.exception("set_active_conditions failed")
            self.report({"ERROR"}, "Could not set the condition state (see log)")
            return {"CANCELLED"}


class ANNO_OT_toggle_active_condition_bit(bpy.types.Operator):
    bl_idname = "anno.toggle_active_condition_bit"
    bl_label = "Toggle State Bit"
    bl_description = "Switch one condition bit of the asset's viewport state on or off"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    bit: IntProperty(name="Bit", default=0, min=0, max=31)

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _root(context) is not None

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            asset = _root(context).anno.asset
            asset.active_conditions = signed(unsigned(asset.active_conditions) ^ (1 << self.bit))
            return {"FINISHED"}
        except Exception:
            log.exception("toggle_active_condition_bit failed")
            self.report({"ERROR"}, "Could not toggle the bit (see log)")
            return {"CANCELLED"}


class ANNO_OT_reset_condition_view(bpy.types.Operator):
    bl_idname = "anno.reset_condition_view"
    bl_label = "Show Base State"
    bl_description = "Back to the base state: no bits on, no sequence, every element hidden by a condition shown again"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _root(context) is not None

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            root = _root(context)
            if root.anno.asset.active_sequence_uid:
                stop_sequence(root)
            root.anno.asset.active_conditions = 0
            reset_visibility(root)
            return {"FINISHED"}
        except Exception:
            log.exception("reset_condition_view failed")
            self.report({"ERROR"}, "Could not reset the state (see log)")
            return {"CANCELLED"}


class ANNO_OT_create_state_orientation(bpy.types.Operator):
    bl_idname = "anno.create_state_orientation"
    bl_label = "Add Transform for This State"
    bl_description = (
        "Add an ORIENTATION_TRANSFORM whose Conditions are the active state, holding the object's current "
        "transform. It comes last in the Transformer list, so it wins in this state"
    )
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    object_name: StringProperty(name="Object", default="")

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        screen = getattr(context, "screen", None)
        if screen is not None and screen.is_animation_playing:
            cls.poll_message_set("Pause playback first")
            return False
        return True

    def _target(self, context: bpy.types.Context) -> Any:
        if self.object_name:
            return bpy.data.objects.get(self.object_name)
        return getattr(context, "active_object", None)

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            obj = self._target(context)
            if obj is None or asset_root(obj) is None or not obj.anno.element.spec:
                self.report({"WARNING"}, "No Anno element object")
                return {"CANCELLED"}
            active = active_of(obj)
            if active == 0:
                self.report({"WARNING"}, "The active state is the base state; switch a condition bit on first")
                return {"CANCELLED"}
            add_state_orientation(obj, active)
            return {"FINISHED"}
        except Exception:
            log.exception("create_state_orientation failed")
            self.report({"ERROR"}, "Could not add the transform (see log)")
            return {"CANCELLED"}


class ANNO_OT_condition_info(bpy.types.Operator):
    bl_idname = "anno.condition_info"
    bl_label = "Condition Match"
    bl_options = {"INTERNAL"}  # noqa: RUF012

    tip: StringProperty(name="Tip", default="", options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context: bpy.types.Context, properties: Any) -> str:
        return str(properties.tip)

    def execute(self, context: bpy.types.Context) -> set[str]:
        return {"FINISHED"}


class ANNO_OT_apply_condition_state(bpy.types.Operator):
    bl_idname = "anno.apply_condition_state"
    bl_label = "Re-apply State"
    bl_description = "Place and show the asset's elements again for the active condition state"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _root(context) is not None

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            apply_state(_root(context))
            return {"FINISHED"}
        except Exception:
            log.exception("apply_condition_state failed")
            self.report({"ERROR"}, "Could not apply the state (see log)")
            return {"CANCELLED"}


BPY_CLASSES = (
    ANNO_OT_set_active_conditions,
    ANNO_OT_toggle_active_condition_bit,
    ANNO_OT_reset_condition_view,
    ANNO_OT_create_state_orientation,
    ANNO_OT_condition_info,
    ANNO_OT_apply_condition_state,
)
