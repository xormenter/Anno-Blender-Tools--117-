"""ANNO_PT_overlays: toggles of the viewport aids (``scene.anno_overlays``)."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge.error_log import report_error
from ..overlays.overlay_settings import TOGGLE_NAMES
from .panel_helpers import find_asset_root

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
            _draw_feedback_toggle(self, context)
        except Exception:
            report_error("overlay panel failed to draw", once=True, logger=log)
            layout.label(text="Overlay panel failed, see the log", icon="ERROR")


def _draw_feedback_toggle(self: Any, context: Any) -> None:
    """Appended to the viewport overlay popover: the Show feedback toggle of the active asset."""
    try:
        root = find_asset_root(getattr(context, "active_object", None))
        if root is not None:
            self.layout.prop(root.anno_feedback_preview, "show", text="Show feedback")
    except Exception:
        report_error("feedback overlay toggle failed to draw", once=True, logger=log)


def register_extra() -> None:
    """Add Show feedback to the viewport overlay popover."""
    bpy.types.VIEW3D_PT_overlay.append(_draw_feedback_toggle)


def unregister_extra() -> None:
    """Remove it again."""
    bpy.types.VIEW3D_PT_overlay.remove(_draw_feedback_toggle)


BPY_CLASSES = (ANNO_PT_overlays,)
