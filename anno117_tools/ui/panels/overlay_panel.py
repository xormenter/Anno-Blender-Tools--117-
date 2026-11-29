"""ANNO_PT_overlays: toggles of the viewport aids (``scene.anno_overlays``)."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ..overlays.overlay_settings import TOGGLE_NAMES

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50


class ANNO_PT_overlays(bpy.types.Panel):
    bl_idname = "ANNO_PT_overlays"
    bl_label = "Viewport Aids"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno Preview"
    bl_order = 90
    bl_options = frozenset({"DEFAULT_CLOSED"})

    def draw(self, context: Any) -> None:
        """One checkbox per overlay toggle."""
        layout = self.layout
        try:
            settings = getattr(context.scene, "anno_overlays", None)
            if settings is None:
                layout.label(text="Overlay settings unavailable")
                return
            for name in TOGGLE_NAMES:
                layout.prop(settings, name)
        except Exception:
            log.exception("overlay panel failed to draw")
            layout.label(text="Overlay panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_overlays,)
