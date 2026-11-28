"""ANNO_PT_asset: asset settings, export buttons and the MAIN fields."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from .field_drawer import draw_element, draw_sub_elements
from .panel_helpers import active_element_object, draw_operator, find_asset_root, panel_services

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50


class ANNO_PT_asset(bpy.types.Panel):
    bl_idname = "ANNO_PT_asset"
    bl_label = "Asset"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno"
    bl_order = 1

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Shown when the active object belongs to an asset."""
        return find_asset_root(active_element_object(context)) is not None

    def draw(self, context: Any) -> None:
        """Data path, float style, export toggles, Validate / Export buttons and the MAIN element."""
        layout = self.layout
        root = find_asset_root(active_element_object(context))
        if root is None:
            return
        try:
            asset = root.anno.asset
            layout.label(text=root.name, icon="OUTLINER_OB_EMPTY")
            layout.prop(asset, "data_path", text="Data path")
            layout.prop(asset, "float_style")
            row = layout.row(align=True)
            row.prop(asset, "export_cfg", toggle=True, text="CFG")
            row.prop(asset, "export_ifo", toggle=True, text="IFO")
            row.prop(asset, "export_fc", toggle=True, text="FC")
            row = layout.row(align=True)
            draw_operator(row, "anno.validate_asset", text="Validate", icon="CHECKMARK")
            draw_operator(row, "anno.export_asset", text="Export", icon="EXPORT")
            draw_operator(row, "anno.export_asset_as", text="Export As", icon="FILE_FOLDER")
            services = panel_services(context)
            data = root.anno.element
            if data.spec:
                spec = services.registry.spec(str(data.spec))
                draw_element(
                    layout, data, spec, hidden=frozenset(), registry=services.registry, conditions=services.conditions
                )
                draw_sub_elements(layout, data, services.registry, conditions=services.conditions)
        except Exception:
            log.exception("asset panel failed to draw")
            layout.label(text="Asset panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_asset,)
