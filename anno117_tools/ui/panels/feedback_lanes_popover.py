"""Timeline header popover "Feedback Lanes": lanes on / off and the config filter (16 §4.3)."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge.error_log import report_error
from .panel_helpers import find_asset_root

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 51


class ANNO_PT_feedback_lanes(bpy.types.Panel):
    bl_idname = "ANNO_PT_feedback_lanes"
    bl_label = "Feedback Lanes"
    bl_space_type = "DOPESHEET_EDITOR"
    bl_region_type = "HEADER"

    def draw(self, context: Any) -> None:
        """Lanes toggle and config filter of the active asset."""
        layout = self.layout
        try:
            root = find_asset_root(getattr(context, "active_object", None))
            if root is None:
                layout.label(text="Select an asset")
                return
            props = root.anno_feedback_preview
            layout.prop(props, "show_lanes", text="Show Lanes")
            layout.prop(props, "lanes_config_filter", text="Config (-1 = all)")
        except Exception:
            report_error("feedback lanes popover failed to draw", once=True, logger=log)
            layout.label(text="Feedback Lanes popover failed, see the log", icon="ERROR")


def _draw_header(self: Any, _context: Any) -> None:
    try:
        self.layout.popover("ANNO_PT_feedback_lanes", text="Feedback Lanes")
    except Exception:
        report_error("feedback lanes header failed to draw", once=True, logger=log)


def register_extra() -> None:
    """Append the popover to the dope sheet / timeline header."""
    bpy.types.DOPESHEET_HT_header.append(_draw_header)


def unregister_extra() -> None:
    """Remove it again."""
    bpy.types.DOPESHEET_HT_header.remove(_draw_header)


BPY_CLASSES = (ANNO_PT_feedback_lanes,)
