"""anno.copy_to_asset: copy the selected parts into another asset of the file."""

from __future__ import annotations

import logging
from typing import Any, ClassVar

import bpy
from bpy.props import EnumProperty

from ...bridge import kinds
from ...bridge.services.copy_service import copy_to_asset

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 30

# Blender needs the item strings of a dynamic enum to stay alive.
_ITEMS_CACHE: list[tuple[str, str, str]] = []


def _asset_items(_self: Any, context: bpy.types.Context | None) -> list[tuple[str, str, str]]:
    _ITEMS_CACHE.clear()
    for obj in bpy.data.objects:
        if obj.anno.kind == kinds.ASSET:
            _ITEMS_CACHE.append((obj.name, obj.name, ""))
    return _ITEMS_CACHE


def _selected_parts(context: bpy.types.Context) -> list[bpy.types.Object]:
    return [o for o in context.selected_objects if o.anno.kind not in (kinds.NONE, kinds.ASSET)]


class ANNO_OT_copy_to_asset(bpy.types.Operator):
    """Copy the selected parts (and their children) into another asset"""

    bl_idname = "anno.copy_to_asset"
    bl_label = "Copy to Asset"
    bl_options: ClassVar[set[str]] = {"REGISTER", "UNDO"}

    __annotations__ = {"target": EnumProperty(name="Target Asset", items=_asset_items)}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return bool(_selected_parts(context))

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        return context.window_manager.invoke_props_dialog(self)  # type: ignore[no-any-return]

    def execute(self, context: bpy.types.Context) -> set[str]:
        root = bpy.data.objects.get(str(getattr(self, "target", "")))
        if root is None:
            self.report({"ERROR"}, "Choose a target asset")
            return {"CANCELLED"}
        try:
            copies = copy_to_asset(_selected_parts(context), root)
        except Exception as exc:
            log.exception("copy to asset %s failed", root.name)
            self.report({"ERROR"}, f"Copy failed: {exc}")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Copied {len(copies)} object(s) to {root.name}")
        return {"FINISHED"}


BPY_CLASSES = (ANNO_OT_copy_to_asset,)

try:
    from ..menus.menu_item import MenuItem
except ImportError:  # menu_item.py is created by another task; the entry appears once it exists
    MENU_ITEMS: tuple[Any, ...] = ()
else:
    MENU_ITEMS = (MenuItem("OBJECT_CONTEXT", "anno.copy_to_asset", "Copy to Asset", icon="DUPLICATE"),)
