"""ANNO_PT_asset: the asset's name, Select root and Export; parent of Setup, State, Validation and Display."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge.error_log import report_error
from .panel_helpers import active_element_object, draw_operator, find_asset_root

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50


class ANNO_PT_asset(bpy.types.Panel):
    bl_idname = "ANNO_PT_asset"
    bl_label = "Asset"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno"
    bl_order = 10

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Shown when the active object belongs to an asset."""
        return find_asset_root(active_element_object(context)) is not None

    def draw(self, context: Any) -> None:
        """Root name, Select (from a child) / Validate / Export buttons; the MAIN element is the Element panel's."""
        layout = self.layout
        active = active_element_object(context)
        root = find_asset_root(active)
        if root is None:
            return
        try:
            row = layout.row(align=True)
            row.label(text=root.name, icon="OUTLINER_OB_EMPTY")
            if active is not root:
                draw_operator(row, "anno.select_asset_root", text="Select asset root", icon="RESTRICT_SELECT_OFF")
            row = layout.row(align=True)
            draw_operator(row, "anno.validate_asset", text="Validate", icon="CHECKMARK")
            draw_operator(row, "anno.export_asset", text="Export", icon="EXPORT")
        except Exception:
            report_error("asset panel failed to draw", once=True, logger=log)
            layout.label(text="Asset panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_asset,)
