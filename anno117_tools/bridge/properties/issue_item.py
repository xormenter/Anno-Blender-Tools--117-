"""AnnoIssueItem: one validation issue shown in the validation panel (docs/architecture.md)."""

from __future__ import annotations

import bpy
from bpy.props import EnumProperty, StringProperty

_SEVERITY_ITEMS = (
    ("INFO", "Info", ""),
    ("WARNING", "Warning", ""),
    ("ERROR", "Error", ""),
)


class AnnoIssueItem(bpy.types.PropertyGroup):
    __annotations__ = {
        "severity": EnumProperty(name="Severity", items=_SEVERITY_ITEMS, default="INFO"),
        "code": StringProperty(name="Code", default=""),
        "message": StringProperty(name="Message", default=""),
        "element_uid": StringProperty(name="Element UID", default=""),
        "fix_id": StringProperty(name="Fix", default=""),
    }


BPY_CLASSES = (AnnoIssueItem,)
REGISTER_PRIORITY = 0
