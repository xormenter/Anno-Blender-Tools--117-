"""Object context menu (right click in the 3D viewport): an "Anno" submenu fitting the active object."""

from __future__ import annotations

import logging

import bpy

from .menu_collect import context_items

log = logging.getLogger(__name__)


class VIEW3D_MT_anno_object(bpy.types.Menu):
    bl_idname = "VIEW3D_MT_anno_object"
    bl_label = "Anno"

    def draw(self, context: bpy.types.Context) -> None:
        try:
            # some of these have a dialog (Export As, Copy to Asset): invoke them like a panel button does
            self.layout.operator_context = "INVOKE_DEFAULT"
            for item in context_items(context):
                self.layout.operator(item.operator, text=item.text, icon=item.icon)
        except Exception:
            log.exception("drawing the Anno object menu failed")
            self.layout.label(text="Anno menu error (see log)", icon="ERROR")


def _draw(self: bpy.types.Menu, context: bpy.types.Context) -> None:
    try:
        if context_items(context):
            self.layout.separator()
            self.layout.menu(VIEW3D_MT_anno_object.bl_idname)
    except Exception:
        log.exception("drawing the Anno object context entry failed")
        self.layout.label(text="Anno menu error (see log)", icon="ERROR")


def register_extra() -> None:
    """Append the Anno entries to the object context menu."""
    bpy.types.VIEW3D_MT_object_context_menu.append(_draw)


def unregister_extra() -> None:
    """Remove them again."""
    bpy.types.VIEW3D_MT_object_context_menu.remove(_draw)


BPY_CLASSES = (VIEW3D_MT_anno_object,)
REGISTER_PRIORITY = 41
