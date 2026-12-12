"""Operators of the Feedback panel: configs, loops, steps and branch arms (16 §8.3)."""

from __future__ import annotations

import logging
from typing import Any

import bpy
from bpy.props import EnumProperty, IntProperty

from ...bridge.feedback import feedback_editor as editor
from ...bridge.feedback import feedback_field_edit as field_edit
from ...bridge.feedback.feedback_edit_state import active_config, active_loop, active_step, edit_props
from ...bridge.feedback.feedback_nodes import (
    BRANCH_ITEM,
    STEP,
    find_feedback_group,
    node_int,
    step_type_name,
    sub_nodes,
)
from ...bridge.mapping.condition_state import asset_root
from ...core.feedback import feedback_templates as tpl

log = logging.getLogger(__name__)

_KIND_ITEMS = [(str(k), step_type_name(k), "") for k in tpl.STEP_KINDS]


def feedback_group(context: Any) -> Any:
    """The FEEDBACK_GROUP of the active object, None without one."""
    return find_feedback_group(getattr(context, "active_object", None))


def resimulate(group: Any) -> None:
    """Schedule the debounced re-sim of the asset of ``group`` (only does something while its preview is on)."""
    try:
        from ...bridge.feedback.actor_driver import schedule_resim

        schedule_resim(asset_root(group))
    except Exception:
        log.exception("feedback re-sim could not be scheduled")


class FeedbackEditOperator(bpy.types.Operator):
    """Base: run ``edit(group)`` on the active feedback group and schedule the re-sim."""

    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return feedback_group(context) is not None

    def edit(self, group: Any) -> None:
        raise NotImplementedError

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            group = feedback_group(context)
            self.edit(group)
            resimulate(group)
            return {"FINISHED"}
        except Exception:
            log.exception("%s failed", self.bl_idname)
            self.report({"ERROR"}, f"{self.bl_label} failed (see log)")
            return {"CANCELLED"}


def _select_config(group: Any, index: int) -> None:
    props = edit_props(group)
    props.config_index, props.loop_index, props.step_index = index, 0, -1


class ANNO_OT_feedback_config_add(FeedbackEditOperator):
    bl_idname = "anno.feedback_config_add"
    bl_label = "Add Config"
    bl_description = "Add an empty feedback config"

    def edit(self, group: Any) -> None:
        _select_config(group, editor.add_config(group))


class ANNO_OT_feedback_config_duplicate(FeedbackEditOperator):
    bl_idname = "anno.feedback_config_duplicate"
    bl_label = "Duplicate Config"
    bl_description = "Copy the picked config with its loops and steps"

    def edit(self, group: Any) -> None:
        config = active_config(group, sub_nodes(group.anno.element.sub_elements))
        if config is not None:
            _select_config(group, editor.duplicate_config(group, config.index))


class ANNO_OT_feedback_config_remove(FeedbackEditOperator):
    bl_idname = "anno.feedback_config_remove"
    bl_label = "Remove Config"
    bl_description = "Remove the picked config"

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        return set(
            context.window_manager.invoke_confirm(
                self, event, message="Remove the picked config with its loops and steps?"
            )
        )

    def edit(self, group: Any) -> None:
        config = active_config(group, sub_nodes(group.anno.element.sub_elements))
        if config is not None:
            editor.remove_config(group, config.index)
            _select_config(group, -1)


class ANNO_OT_feedback_config_move(FeedbackEditOperator):
    bl_idname = "anno.feedback_config_move"
    bl_label = "Move Config"
    bl_description = "Move the picked config up or down"

    delta: IntProperty(name="Delta", default=1)  # type: ignore[valid-type]

    def edit(self, group: Any) -> None:
        config = active_config(group, sub_nodes(group.anno.element.sub_elements))
        if config is not None:
            edit_props(group).config_index = editor.move_config(group, config.index, self.delta)


class ANNO_OT_feedback_loop_add(FeedbackEditOperator):
    bl_idname = "anno.feedback_loop_add"
    bl_label = "Add Loop"
    bl_description = "Add an empty loop to the picked config"

    def edit(self, group: Any) -> None:
        config = active_config(group, sub_nodes(group.anno.element.sub_elements))
        new = -1 if config is None else editor.add_loop(group, config.index)
        if new >= 0:
            props = edit_props(group)
            props.loop_index = int(str(group.anno.element.sub_elements[new].list_key).removeprefix("Loop"))
            props.step_index = -1


class ANNO_OT_feedback_loop_remove(FeedbackEditOperator):
    bl_idname = "anno.feedback_loop_remove"
    bl_label = "Remove Loop"
    bl_description = "Remove the picked loop with its steps"

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        return set(context.window_manager.invoke_confirm(self, event, message="Remove the picked loop with its steps?"))

    def edit(self, group: Any) -> None:
        nodes = sub_nodes(group.anno.element.sub_elements)
        config = active_config(group, nodes)
        view = None if config is None else active_loop(group, nodes, config)
        if view is not None:
            editor.remove_loop(group, view.loop.index)
            props = edit_props(group)
            props.loop_index, props.step_index = 0, -1


class ANNO_OT_feedback_loop_select(FeedbackEditOperator):
    bl_idname = "anno.feedback_loop_select"
    bl_label = "Pick Loop"
    bl_description = "Edit this loop"
    bl_options = {"INTERNAL"}  # noqa: RUF012

    number: IntProperty(name="Loop", default=0, min=0, max=2)  # type: ignore[valid-type]

    def edit(self, group: Any) -> None:
        props = edit_props(group)
        props.loop_index, props.step_index = self.number, -1


class ANNO_OT_feedback_step_add(FeedbackEditOperator):
    bl_idname = "anno.feedback_step_add"
    bl_label = "Add Step"
    bl_description = "Add a step after the picked one (or at the end of the loop)"

    kind: EnumProperty(name="Type", items=_KIND_ITEMS, default="1")  # type: ignore[valid-type]

    def edit(self, group: Any) -> None:
        nodes = sub_nodes(group.anno.element.sub_elements)
        config = active_config(group, nodes)
        view = None if config is None else active_loop(group, nodes, config)
        if view is None or view.container is None:
            return
        current = active_step(group, nodes)
        new = editor.add_step(
            group, None if current is None else current.index, int(self.kind), container=view.container.index
        )
        if new >= 0:
            edit_props(group).step_index = new


class ANNO_OT_feedback_step_duplicate(FeedbackEditOperator):
    bl_idname = "anno.feedback_step_duplicate"
    bl_label = "Duplicate Step"
    bl_description = "Copy the picked step or branch arm"

    def edit(self, group: Any) -> None:
        current = active_step(group, sub_nodes(group.anno.element.sub_elements))
        if current is not None:
            new = editor.duplicate_step(group, current.index)
            if new >= 0:
                edit_props(group).step_index = new


class ANNO_OT_feedback_step_remove(FeedbackEditOperator):
    bl_idname = "anno.feedback_step_remove"
    bl_label = "Remove Step"
    bl_description = "Remove the picked step or branch arm"

    def edit(self, group: Any) -> None:
        current = active_step(group, sub_nodes(group.anno.element.sub_elements))
        if current is not None:
            editor.remove_step(group, current.index)
            edit_props(group).step_index = -1


class ANNO_OT_feedback_step_move(FeedbackEditOperator):
    bl_idname = "anno.feedback_step_move"
    bl_label = "Move Step"
    bl_description = "Move the picked step or arm up or down"

    delta: IntProperty(name="Delta", default=1)  # type: ignore[valid-type]

    def edit(self, group: Any) -> None:
        current = active_step(group, sub_nodes(group.anno.element.sub_elements))
        if current is not None:
            new = editor.move_step(group, current.index, self.delta)
            if new >= 0:
                edit_props(group).step_index = new


class ANNO_OT_feedback_arm_add(FeedbackEditOperator):
    bl_idname = "anno.feedback_arm_add"
    bl_label = "Add Branch Arm"
    bl_description = "Add an arm to the picked branch"

    def edit(self, group: Any) -> None:
        nodes = sub_nodes(group.anno.element.sub_elements)
        current = active_step(group, nodes)
        if current is None:
            return
        branch = current.parent if current.spec == BRANCH_ITEM else current.index
        if nodes[branch].spec == STEP and node_int(nodes[branch], "elementType") == tpl.BRANCH:
            new = editor.add_branch_arm(group, branch)
            if new >= 0:
                edit_props(group).step_index = new


class ANNO_OT_feedback_guid_remove(FeedbackEditOperator):
    bl_idname = "anno.feedback_guid_remove"
    bl_label = "Remove GUID"
    bl_description = "Remove this GUID from the actors of the config"

    position: IntProperty(name="Position", default=-1)  # type: ignore[valid-type]

    def edit(self, group: Any) -> None:
        config = active_config(group, sub_nodes(group.anno.element.sub_elements))
        if config is not None:
            field_edit.remove_guid(group, config.index, self.position)


class ANNO_MT_feedback_add_step(bpy.types.Menu):
    bl_idname = "ANNO_MT_feedback_add_step"
    bl_label = "Add Step"

    def draw(self, context: Any) -> None:
        for value, name, _ in _KIND_ITEMS:
            self.layout.operator("anno.feedback_step_add", text=name).kind = value


BPY_CLASSES = (
    ANNO_OT_feedback_config_add,
    ANNO_OT_feedback_config_duplicate,
    ANNO_OT_feedback_config_remove,
    ANNO_OT_feedback_config_move,
    ANNO_OT_feedback_loop_add,
    ANNO_OT_feedback_loop_remove,
    ANNO_OT_feedback_loop_select,
    ANNO_OT_feedback_step_add,
    ANNO_OT_feedback_step_duplicate,
    ANNO_OT_feedback_step_remove,
    ANNO_OT_feedback_step_move,
    ANNO_OT_feedback_arm_add,
    ANNO_OT_feedback_guid_remove,
    ANNO_MT_feedback_add_step,
)
