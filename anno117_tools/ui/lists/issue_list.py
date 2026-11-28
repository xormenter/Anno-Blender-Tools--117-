"""UIList of the validation issues: severity icon, message, Select and Fix buttons."""

from __future__ import annotations

from typing import Any

import bpy

from ..panels.panel_helpers import draw_operator

REGISTER_PRIORITY = 50
SEVERITY_ICONS: dict[str, str] = {"INFO": "INFO", "WARNING": "ERROR", "ERROR": "CANCEL"}


def severity_icon(severity: str) -> str:
    """Blender icon name for a severity name."""
    return SEVERITY_ICONS.get(severity, "QUESTION")


class ANNO_UL_issues(bpy.types.UIList):
    bl_idname = "ANNO_UL_issues"

    def draw_item(
        self,
        context: Any,
        layout: Any,
        data: Any,
        item: Any,
        icon: int,
        active_data: Any,
        active_propname: str,
        index: int,
    ) -> None:
        """Draw ``<icon> message [Select] [Fix]``."""
        row = layout.row(align=True)
        row.label(text=str(item.message), icon=severity_icon(str(item.severity)))
        if str(item.element_uid):
            draw_operator(row, "anno.select_issue", text="", icon="RESTRICT_SELECT_OFF", index=index)
        if str(item.fix_id):
            draw_operator(row, "anno.apply_fix", text="Fix", icon="TOOL_SETTINGS", issue_index=index)


BPY_CLASSES = (ANNO_UL_issues,)
