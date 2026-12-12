"""AnnoLodItem: one level of detail of a model object (docs/architecture.md)."""

from __future__ import annotations

import bpy
from bpy.props import IntProperty, PointerProperty, StringProperty


class AnnoLodItem(bpy.types.PropertyGroup):
    __annotations__ = {
        "mesh": PointerProperty(name="Mesh", type=bpy.types.Mesh),
        "data_path": StringProperty(name="Data Path", default=""),
        "lod": IntProperty(name="LOD", default=0),
    }


BPY_CLASSES = (AnnoLodItem,)
REGISTER_PRIORITY = 0
