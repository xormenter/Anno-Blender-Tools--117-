"""ANNO_PT_display: viewport preview settings (lights, player color, night); a sub-panel of Asset."""

from __future__ import annotations

import logging
from typing import Any, ClassVar

import bpy

from ...bridge.error_log import report_error
from .panel_helpers import active_element_object, find_asset_root

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 51  # after its parent ANNO_PT_asset


class ANNO_PT_display(bpy.types.Panel):
    bl_idname = "ANNO_PT_display"
    bl_label = "Display"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno"
    bl_parent_id = "ANNO_PT_asset"
    bl_order = 30
    bl_options: ClassVar[set[str]] = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Shown when the active object belongs to an asset."""
        return find_asset_root(active_element_object(context)) is not None

    def draw(self, context: Any) -> None:
        """Lights (with the time of day slider), player color and night."""
        layout = self.layout
        try:
            project = context.scene.anno_project
            row = layout.row(align=True)
            row.prop(project, "light_preview_mode", text="Lights")
            if project.light_preview_mode == "TIME":
                row.prop(project, "light_preview_t", text="t", slider=True)
            row = layout.row(align=True)
            row.prop(project, "player_color", text="Player")
            row.prop(project, "night_preview", text="Night", toggle=True)
        except Exception:
            report_error("display panel failed to draw", once=True, logger=log)
            layout.label(text="Display panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_display,)
