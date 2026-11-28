"""AnnoModelProperties: LOD list and skinning flag of a model object (01 §7)."""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, CollectionProperty, IntProperty

from .lod_item import AnnoLodItem


class AnnoModelProperties(bpy.types.PropertyGroup):
    __annotations__ = {
        "lods": CollectionProperty(name="LODs", type=AnnoLodItem),
        "active_lod": IntProperty(name="Active LOD", default=0),
        "skinned": BoolProperty(name="Skinned", default=False),
    }


BPY_CLASSES = (AnnoModelProperties,)
REGISTER_PRIORITY = 7
