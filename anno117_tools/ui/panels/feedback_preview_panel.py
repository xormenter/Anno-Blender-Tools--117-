"""ANNO_PT_feedback_preview: feedback simulation controls of the Anno Preview tab (16 §4.2, §4.3)."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge import kinds
from ...bridge.error_log import report_error
from ...bridge.feedback.feedback_services import cached_result
from .panel_helpers import draw_operator, find_asset_root

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50


def window_text(result: Any) -> str:
    """``"Window 84 s (longest round: config 0 · actor 2)"`` of a SimResult; empty without one."""
    if result is None:
        return ""
    config, actor = result.longest
    text = f"Window {result.window:.0f} s"
    return text if config < 0 else f"{text} (longest round: config {config} · actor {actor})"


def draw_feedback_preview(layout: Any, root: Any) -> None:
    """Draw the preview controls of the asset root."""
    props = root.anno_feedback_preview
    layout.prop(props, "show", toggle=True, icon="PLAY")
    col = layout.column()
    col.enabled = bool(props.show)
    col.prop(props, "loop")
    row = col.row(align=True)
    row.prop(props, "seed")
    draw_operator(row, "anno.feedback_preview_reroll", text="Reroll", icon="FILE_REFRESH")
    row = col.row(align=True)
    row.prop(props, "window_auto", text="Auto")
    sub = row.row(align=True)
    sub.enabled = not props.window_auto
    sub.prop(props, "window_seconds", text="")
    row = col.row(align=True)
    draw_operator(row, "anno.feedback_preview_extend", text="Extend", icon="ADD")
    draw_operator(row, "anno.feedback_preview_fit_range", text="Fit Range", icon="FULLSCREEN_ENTER")
    label = window_text(cached_result(root))
    if label:
        col.label(text=label)
    row = col.row(align=True)
    row.prop(props, "animate")
    row.prop(props, "unit_lod", text="")
    row = col.row(align=True)
    row.prop(props, "show_props")
    row.prop(props, "show_waiting", text="Waiting Units")
    col.prop(props, "roll_create_chance")
    col.prop(props, "show_lanes", text="Show lanes in timeline")
    draw_operator(layout, "anno.feedback_preview_clear", text="Clear Feedback Preview", icon="TRASH")


class ANNO_PT_feedback_preview(bpy.types.Panel):
    bl_idname = "ANNO_PT_feedback_preview"
    bl_label = "Feedback Preview"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno Preview"
    bl_order = 1

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Visible when the active object belongs to an asset."""
        try:
            obj = getattr(context, "active_object", None)
            return obj is not None and str(obj.anno.kind) != kinds.NONE and find_asset_root(obj) is not None
        except Exception:
            log.exception("feedback preview panel poll failed")
            return False

    def draw(self, context: Any) -> None:
        """Draw the controls."""
        try:
            root = find_asset_root(context.active_object)
            if root is not None:
                draw_feedback_preview(self.layout, root)
        except Exception:
            report_error("feedback preview panel failed to draw", once=True, logger=log)
            self.layout.label(text="Feedback preview failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_feedback_preview,)
