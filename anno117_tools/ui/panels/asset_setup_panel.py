"""ANNO_PT_asset_setup: data path, float style, export toggles; a sub-panel of Asset."""

from __future__ import annotations

import logging
from typing import Any, ClassVar

import bpy

from ...bridge.error_log import report_error
from .panel_helpers import active_element_object, draw_operator, find_asset_root

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 51  # after its parent ANNO_PT_asset


class ANNO_PT_asset_setup(bpy.types.Panel):
    bl_idname = "ANNO_PT_asset_setup"
    bl_label = "Setup"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno"
    bl_parent_id = "ANNO_PT_asset"
    bl_order = 0
    bl_options: ClassVar[set[str]] = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Shown when the active object belongs to an asset."""
        return find_asset_root(active_element_object(context)) is not None

    def draw(self, context: Any) -> None:
        """Data path, float style, export toggles, Export As and Make all instances real."""
        layout = self.layout
        root = find_asset_root(active_element_object(context))
        if root is None:
            return
        try:
            asset = root.anno.asset
            layout.prop(asset, "data_path", text="Data Path")
            layout.prop(asset, "float_style")
            row = layout.row(align=True)
            row.prop(asset, "export_cfg", toggle=True, text="CFG")
            row.prop(asset, "export_ifo", toggle=True, text="IFO")
            row.prop(asset, "export_fc", toggle=True, text="FC")
            draw_operator(layout, "anno.export_asset_as", text="Export As", icon="FILE_FOLDER")
            draw_operator(
                layout, "anno.make_all_real", text="Make All Instances Real", icon="OUTLINER_OB_GROUP_INSTANCE"
            )
        except Exception:
            report_error("asset setup panel failed to draw", once=True, logger=log)
            layout.label(text="Asset setup panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_asset_setup,)
