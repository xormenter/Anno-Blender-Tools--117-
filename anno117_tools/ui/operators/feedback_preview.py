"""Operators of the feedback preview (16 §4.2, §4.3, §8.2): toggle, reroll, extend, fit range, clear, jump to a step."""

from __future__ import annotations

import logging
from typing import Any

import bpy
from bpy.props import IntProperty

from ...bridge.feedback import actor_driver
from ...bridge.feedback.feedback_edit_state import select_step
from ...bridge.feedback.feedback_nodes import (
    CONFIG,
    child_nodes,
    find_feedback_group,
    loop_containers,
    step_rows,
    sub_nodes,
)
from ..panels.panel_helpers import find_asset_root
from .sidebar_tab import show_sidebar_tab

log = logging.getLogger(__name__)


def _root(context: bpy.types.Context) -> Any:
    obj = getattr(context, "active_object", None)
    return find_asset_root(obj) if obj is not None else None


class _RootOperator(bpy.types.Operator):
    """Base: needs an asset root, runs ``run`` and never raises."""

    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _root(context) is not None

    def run(self, context: bpy.types.Context, root: Any) -> None:
        raise NotImplementedError

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            root = _root(context)
            if root is None:
                return {"CANCELLED"}
            self.run(context, root)
            return {"FINISHED"}
        except Exception:
            log.exception("%s failed", self.bl_idname)
            self.report({"ERROR"}, "Feedback preview failed, see the log")
            return {"CANCELLED"}


class ANNO_OT_feedback_preview_toggle(_RootOperator):
    bl_idname = "anno.feedback_preview_toggle"
    bl_label = "Toggle Feedback Preview"
    bl_description = "Show or hide the simulated feedback actors"

    def run(self, context: bpy.types.Context, root: Any) -> None:
        actor_driver.show(context, root, not bool(root.anno_feedback_preview.show))


class ANNO_OT_feedback_preview_reroll(_RootOperator):
    bl_idname = "anno.feedback_preview_reroll"
    bl_label = "Reroll"
    bl_description = "Pick a new random seed and simulate again"

    def run(self, context: bpy.types.Context, root: Any) -> None:
        actor_driver.reroll(context, root)


class ANNO_OT_feedback_preview_extend(_RootOperator):
    bl_idname = "anno.feedback_preview_extend"
    bl_label = "Extend"
    bl_description = "Add another round to the simulated window"

    def run(self, context: bpy.types.Context, root: Any) -> None:
        actor_driver.extend(context, root)


class ANNO_OT_feedback_preview_fit_range(_RootOperator):
    bl_idname = "anno.feedback_preview_fit_range"
    bl_label = "Fit Range"
    bl_description = "Set the preview range to the simulated window"

    def run(self, context: bpy.types.Context, root: Any) -> None:
        actor_driver.fit_range(context, root)


class ANNO_OT_feedback_preview_clear(_RootOperator):
    bl_idname = "anno.feedback_preview_clear"
    bl_label = "Clear Feedback Preview"
    bl_description = "Remove all preview actors and strips and restore the preview range"

    def run(self, context: bpy.types.Context, root: Any) -> None:
        actor_driver.clear(context, root)


class ANNO_OT_feedback_select_step(bpy.types.Operator):
    bl_idname = "anno.feedback_select_step"
    bl_label = "Show Step"
    bl_description = "Select this step in Anno Animation > Feedback"
    bl_options = {"INTERNAL"}  # noqa: RUF012

    config: IntProperty(default=0, min=0)  # type: ignore[valid-type]
    loop: IntProperty(default=0, min=0)  # type: ignore[valid-type]
    step: IntProperty(default=0, min=0)  # type: ignore[valid-type]

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        obj = getattr(context, "active_object", None)
        return obj is not None and find_feedback_group(obj) is not None

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            group = find_feedback_group(context.active_object)
            if group is None:
                return {"CANCELLED"}
            nodes = sub_nodes(group.anno.element.sub_elements)
            configs = child_nodes(nodes, -1, CONFIG)
            containers = loop_containers(nodes, configs[self.config]) if self.config < len(configs) else []
            rows = step_rows(nodes, containers[self.loop]) if self.loop < len(containers) else []
            if self.step >= len(rows) or not select_step(group, rows[self.step][0].index):
                return {"CANCELLED"}
            if not show_sidebar_tab(context, "Anno Animation"):
                self.report({"INFO"}, "See Anno Animation > Feedback")
            return {"FINISHED"}
        except Exception:
            log.exception("select feedback step failed")
            return {"CANCELLED"}


class ANNO_OT_feedback_config_eye(bpy.types.Operator):
    bl_idname = "anno.feedback_config_eye"
    bl_label = "Show or Hide Config"
    bl_description = "Show or hide the actors of this config in the feedback preview"
    bl_options = {"INTERNAL"}  # noqa: RUF012

    config: IntProperty(default=0, min=0)  # type: ignore[valid-type]

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            root = find_asset_root(context.active_object)
            if root is None:
                return {"CANCELLED"}
            hidden = root.anno_feedback_preview.hidden
            item = next((h for h in hidden if h.config_key == self.config), None)
            if item is None:
                item = hidden.add()
                item.config_key = self.config
            item.hidden = not item.hidden
            return {"FINISHED"}
        except Exception:
            log.exception("feedback config eye failed")
            return {"CANCELLED"}


BPY_CLASSES = (
    ANNO_OT_feedback_config_eye,
    ANNO_OT_feedback_preview_toggle,
    ANNO_OT_feedback_preview_reroll,
    ANNO_OT_feedback_preview_extend,
    ANNO_OT_feedback_preview_fit_range,
    ANNO_OT_feedback_preview_clear,
    ANNO_OT_feedback_select_step,
)
