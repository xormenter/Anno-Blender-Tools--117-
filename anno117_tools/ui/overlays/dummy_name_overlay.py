"""Name label next to every visible feedback dummy (toggle ``show_dummy_names``, off by default)."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge import kinds
from ...bridge.session_state import get_session
from .overlay_settings import overlay_enabled

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 60
FONT_SIZE = 11.0
LABEL_OFFSET = 12.0  # pixels right of the dummy, clear of the click handle
TEXT_COLOR = (1.0, 1.0, 1.0, 0.85)
ACTIVE_COLOR = (1.0, 0.85, 0.3, 1.0)
_NAME = "dummy_names"


def named_dummies(context: Any) -> list[Any]:
    """Visible dummies that need a label (Blender already labels those with ``show_name``)."""
    return [obj for obj in context.visible_objects if str(obj.anno.kind) == kinds.DUMMY and not obj.show_name]


def draw_names() -> None:
    """Draw callback (POST_PIXEL). Never raises."""
    try:
        context = bpy.context
        if not overlay_enabled(context.scene, "show_dummy_names"):
            return
        if not context.space_data.overlay.show_overlays:
            return
        import blf
        from bpy_extras import view3d_utils

        scale = context.preferences.system.ui_scale
        active = context.active_object
        blf.size(0, FONT_SIZE * scale)
        blf.enable(0, blf.SHADOW)
        blf.shadow(0, 3, 0.0, 0.0, 0.0, 0.9)
        try:
            for obj in named_dummies(context):
                point = view3d_utils.location_3d_to_region_2d(
                    context.region, context.region_data, obj.matrix_world.translation
                )
                if point is None:  # behind the view
                    continue
                blf.color(0, *(ACTIVE_COLOR if obj == active else TEXT_COLOR))
                blf.position(0, point[0] + LABEL_OFFSET * scale, point[1] - FONT_SIZE * scale / 3.0, 0)
                blf.draw(0, obj.name)
        finally:
            blf.disable(0, blf.SHADOW)
    except Exception:
        log.exception("dummy name overlay draw failed")


def register_extra() -> None:
    """Install the draw handler (replacing an earlier one)."""
    unregister_extra()
    get_session().set_draw_handler(_NAME, bpy.types.SpaceView3D, draw_names, "POST_PIXEL")


def unregister_extra() -> None:
    """Remove the draw handler (safe when none is installed)."""
    get_session().remove_draw_handler(_NAME)


BPY_CLASSES: tuple[type, ...] = ()
