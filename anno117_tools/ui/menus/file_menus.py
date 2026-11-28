"""File > Import / Export entries."""

from __future__ import annotations

import bpy

from .menu_collect import draw_items


def _import(self: bpy.types.Menu, context: bpy.types.Context) -> None:
    draw_items(self.layout, "IMPORT")


def _export(self: bpy.types.Menu, context: bpy.types.Context) -> None:
    draw_items(self.layout, "EXPORT")


def register_extra() -> None:
    """Append the entries to File > Import and File > Export."""
    bpy.types.TOPBAR_MT_file_import.append(_import)
    bpy.types.TOPBAR_MT_file_export.append(_export)


def unregister_extra() -> None:
    """Remove them again."""
    bpy.types.TOPBAR_MT_file_import.remove(_import)
    bpy.types.TOPBAR_MT_file_export.remove(_export)


BPY_CLASSES: tuple[type, ...] = ()
REGISTER_PRIORITY = 40
