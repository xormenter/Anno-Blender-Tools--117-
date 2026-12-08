"""The "Anno" section of the viewport Overlays popover: viewport aids (``scene.anno_overlays``) and Show feedback."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge.error_log import report_error
from ..overlays.overlay_settings import TOGGLE_NAMES
from .panel_helpers import find_asset_root

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50


def draw_overlay_section(self: Any, context: Any) -> None:
    """Appended to the viewport overlay popover: one checkbox per viewport aid, then the asset's Show feedback."""
    try:
        layout = self.layout
        layout.separator()
        layout.label(text="Anno")
        column = layout.column(align=True)
        settings = getattr(context.scene, "anno_overlays", None)
        if settings is not None:
            for name in TOGGLE_NAMES:
                column.prop(settings, name)
        root = find_asset_root(getattr(context, "active_object", None))
        if root is not None:
            column.prop(root.anno_feedback_preview, "show", text="Show Feedback")
    except Exception:
        report_error("overlay popover section failed to draw", once=True, logger=log)


def register_extra() -> None:
    """Add the Anno section to the viewport overlay popover."""
    bpy.types.VIEW3D_PT_overlay.append(draw_overlay_section)


def unregister_extra() -> None:
    """Remove it again."""
    bpy.types.VIEW3D_PT_overlay.remove(draw_overlay_section)
