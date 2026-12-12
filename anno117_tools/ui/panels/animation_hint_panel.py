"""ANNO_PT_animation_hint: keeps the Anno Animation tab visible and says what to select when it is empty."""

from __future__ import annotations

import logging
from typing import Any, ClassVar

import bpy

from ...bridge.error_log import report_error
from .panel_helpers import active_element_object, find_asset_root

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50


class ANNO_PT_animation_hint(bpy.types.Panel):
    bl_idname = "ANNO_PT_animation_hint"
    bl_label = "Anno Animation"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno Animation"
    bl_order = -1
    bl_options: ClassVar[set[str]] = {"HIDE_HEADER"}

    def draw(self, context: Any) -> None:
        """The hint while no part of an asset is active; nothing otherwise."""
        layout = self.layout
        try:
            if find_asset_root(active_element_object(context)) is None:
                layout.label(text="Select an Anno asset (or any part of it) to edit its animation", icon="INFO")
        except Exception:
            report_error("animation hint panel failed to draw", once=True, logger=log)
            layout.label(text="Animation hint panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_animation_hint,)
