"""Click a feedback lane block in the Timeline: playhead to its start, select the step (16 §8.4)."""

from __future__ import annotations

import logging
import math
from typing import Any

import bpy

from ...bridge.feedback.feedback_edit_state import select_step
from ...bridge.feedback.feedback_nodes import find_feedback_group
from ...core.feedback.lane_block import LaneBlock
from ..overlays.feedback_lanes import lane_state, row_y

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 62
_NAMESPACE_KEY = "anno_feedback_lanes_keymap"


def hit_block(blocks: tuple[LaneBlock, ...], region: Any, x: float, y: float) -> LaneBlock | None:
    """The block under region pixel ``(x, y)``, None on empty area."""
    frame = region.view2d.region_to_view(x, y)[0]
    for block in blocks:
        bottom, top = row_y(float(region.height), block.row)
        if bottom <= y <= top and block.frame_start <= frame <= block.frame_end:
            return block
    return None


class ANNO_OT_feedback_lane_click(bpy.types.Operator):
    bl_idname = "anno.feedback_lane_click"
    bl_label = "Select Feedback Step"
    bl_options = {"INTERNAL"}  # noqa: RUF012

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        try:
            state = lane_state(context)
            if state is None or context.region is None:
                return {"PASS_THROUGH"}
            block = hit_block(state[0], context.region, event.mouse_region_x, event.mouse_region_y)
            if block is None:
                return {"PASS_THROUGH"}
            context.scene.frame_set(math.floor(block.frame_start))
            from ..panels.panel_helpers import find_asset_root

            root = find_asset_root(context.active_object)
            group = find_feedback_group(context.active_object) if root is not None else None
            if group is not None:
                select_step(group, block.step_key)
            return {"FINISHED"}
        except Exception:
            log.exception("feedback lane click failed")
            return {"PASS_THROUGH"}


def register_extra() -> None:
    unregister_extra()
    keyconfig = bpy.context.window_manager.keyconfigs.addon
    if keyconfig is None:
        return
    keymap = keyconfig.keymaps.new("Dopesheet", space_type="DOPESHEET_EDITOR", region_type="WINDOW")
    item = keymap.keymap_items.new(ANNO_OT_feedback_lane_click.bl_idname, "LEFTMOUSE", "PRESS")
    bpy.app.driver_namespace[_NAMESPACE_KEY] = (keymap, item)


def unregister_extra() -> None:
    found = bpy.app.driver_namespace.pop(_NAMESPACE_KEY, None)
    if found is not None:
        keymap, item = found
        try:
            keymap.keymap_items.remove(item)
        except Exception:
            log.exception("removing the feedback lane keymap item failed")


BPY_CLASSES = (ANNO_OT_feedback_lane_click,)
