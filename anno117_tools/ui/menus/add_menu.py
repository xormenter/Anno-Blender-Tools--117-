"""Shift+A > Anno submenu."""

from __future__ import annotations

import bpy

from .menu_collect import draw_items


class VIEW3D_MT_anno_add(bpy.types.Menu):
    bl_idname = "VIEW3D_MT_anno_add"
    bl_label = "Anno"

    def draw(self, context: bpy.types.Context) -> None:
        draw_items(self.layout, "ADD")


def _append(self: bpy.types.Menu, context: bpy.types.Context) -> None:
    self.layout.menu(VIEW3D_MT_anno_add.bl_idname, icon="OUTLINER_COLLECTION")


def register_extra() -> None:
    """Append the submenu to Shift+A."""
    bpy.types.VIEW3D_MT_add.append(_append)


def unregister_extra() -> None:
    """Remove the submenu entry again."""
    bpy.types.VIEW3D_MT_add.remove(_append)


BPY_CLASSES = (VIEW3D_MT_anno_add,)
REGISTER_PRIORITY = 40
