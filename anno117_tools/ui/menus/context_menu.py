"""Object context menu (right click in the 3D viewport)."""

from __future__ import annotations

import bpy

from .menu_collect import draw_items


def _draw(self: bpy.types.Menu, context: bpy.types.Context) -> None:
    layout = self.layout
    layout.separator()
    draw_items(layout, "OBJECT_CONTEXT")


def register_extra() -> None:
    """Append the Anno entries to the object context menu."""
    bpy.types.VIEW3D_MT_object_context_menu.append(_draw)


def unregister_extra() -> None:
    """Remove them again."""
    bpy.types.VIEW3D_MT_object_context_menu.remove(_draw)


BPY_CLASSES: tuple[type, ...] = ()
REGISTER_PRIORITY = 41
