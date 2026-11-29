"""Operators of the viewport kind filter: toggle one group's eye / selectability, or apply a preset."""

from __future__ import annotations

import logging
from typing import Any

import bpy
from bpy.props import EnumProperty, StringProperty

from ...bridge import kind_filter
from ...bridge.kind_presets import KIND_PRESETS

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 30


class ANNO_OT_kind_filter_toggle(bpy.types.Operator):
    bl_idname = "anno.kind_filter_toggle"
    bl_label = "Toggle Kind"
    bl_description = "Show/hide or allow/forbid selecting every object of this Anno kind"
    bl_options = frozenset({"REGISTER", "UNDO"})

    group: StringProperty(name="Group", default="")  # type: ignore[valid-type]
    axis: EnumProperty(  # type: ignore[valid-type]
        name="Axis", items=(("VISIBLE", "Visible", ""), ("SELECTABLE", "Selectable", "")), default="VISIBLE"
    )

    def execute(self, context: Any) -> set[str]:
        """Turn the group off when it is fully on, otherwise on (mixed -> on)."""
        group = kind_filter.group_by_key(self.group)
        if group is None:
            self.report({"WARNING"}, f"Unknown kind group {self.group!r}")
            return {"CANCELLED"}
        try:
            layer = context.view_layer
            if self.axis == "VISIBLE":
                kind_filter.set_visible(
                    layer, group, kind_filter.toggle_target(kind_filter.visibility_state(layer, group))
                )
            else:
                kind_filter.set_selectable(
                    layer, group, kind_filter.toggle_target(kind_filter.selectable_state(layer, group))
                )
        except Exception:
            log.exception("kind filter toggle failed for %s", self.group)
            self.report({"ERROR"}, "Kind filter failed, see the log")
            return {"CANCELLED"}
        return {"FINISHED"}


class ANNO_OT_kind_filter_preset(bpy.types.Operator):
    bl_idname = "anno.kind_filter_preset"
    bl_label = "Kind Filter Preset"
    bl_description = "Set visibility and selectability of all Anno kinds at once"
    bl_options = frozenset({"REGISTER", "UNDO"})

    preset: StringProperty(name="Preset", default="ALL")  # type: ignore[valid-type]

    def execute(self, context: Any) -> set[str]:
        """Write the preset to Blender's own flags."""
        preset = next((p for p in KIND_PRESETS if p.key == self.preset), None)
        if preset is None:
            self.report({"WARNING"}, f"Unknown preset {self.preset!r}")
            return {"CANCELLED"}
        try:
            kind_filter.apply_preset(context.view_layer, preset)
        except Exception:
            log.exception("kind filter preset %s failed", self.preset)
            self.report({"ERROR"}, "Kind filter failed, see the log")
            return {"CANCELLED"}
        return {"FINISHED"}


BPY_CLASSES = (ANNO_OT_kind_filter_toggle, ANNO_OT_kind_filter_preset)
