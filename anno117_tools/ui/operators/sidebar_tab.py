"""Jump between sidebar tabs: switch the 3D view's N-panel tab, and select an object then show its tab (18 step 4).

``Region.active_panel_category`` is writable in Blender 5.3; its items exist only once the region has drawn the tab,
so a switch can fail. Then the caller tells the user where to look instead.
"""

from __future__ import annotations

import logging
from typing import Any

import bpy
from bpy.props import StringProperty

from ...bridge.error_log import report_error
from ...bridge.properties.list_selection import select_objects

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50


def show_sidebar_tab(context: Any, category: str) -> bool:
    """Make ``category`` the active N-panel tab of every 3D view on the screen; True when at least one switched."""
    screen = getattr(context, "screen", None)
    if screen is None:
        return False
    switched = False
    for area in screen.areas:
        if area.type != "VIEW_3D":
            continue
        for region in area.regions:
            if region.type != "UI":
                continue
            try:
                region.active_panel_category = category
            except (TypeError, AttributeError, ValueError):  # tab not drawn yet in this region
                continue
            region.tag_redraw()
            switched = True
    return switched


class ANNO_OT_show_element(bpy.types.Operator):
    bl_idname = "anno.show_element"
    bl_label = "Show Element"
    bl_description = "Select this object and show its panel"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    name: StringProperty(name="Object", default="")  # type: ignore[valid-type]
    tab: StringProperty(name="Tab", default="Anno")  # type: ignore[valid-type]
    where: StringProperty(name="Where", default="Anno > Element")  # type: ignore[valid-type]

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            obj = bpy.data.objects.get(self.name)
            if obj is None or not select_objects(context, [obj]):
                self.report({"WARNING"}, f"{self.name} is not in the view layer")
                return {"CANCELLED"}
            if not show_sidebar_tab(context, self.tab):
                self.report({"INFO"}, f"See {self.where}")
            return {"FINISHED"}
        except Exception:
            report_error("show element failed", logger=log)
            self.report({"ERROR"}, "Show element failed (see log)")
            return {"CANCELLED"}


BPY_CLASSES = (ANNO_OT_show_element,)
