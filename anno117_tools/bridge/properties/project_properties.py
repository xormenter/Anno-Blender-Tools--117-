"""AnnoProjectProperties: Scene.anno_project, project-wide state and the issue list (01 §7)."""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, CollectionProperty, FloatVectorProperty, IntProperty, StringProperty

from .issue_item import AnnoIssueItem


class AnnoProjectProperties(bpy.types.PropertyGroup):
    __annotations__ = {
        "mod_root": StringProperty(name="Mod Root", default="", subtype="DIR_PATH"),
        "night_preview": BoolProperty(name="Night Preview", default=False),
        "player_color": FloatVectorProperty(name="Player Color", size=3, default=(0.0, 0.0, 0.0)),
        "issues": CollectionProperty(name="Issues", type=AnnoIssueItem),
        "active_issue": IntProperty(name="Active Issue", default=-1),
    }


BPY_CLASSES = (AnnoProjectProperties,)
REGISTER_PRIORITY = 10
