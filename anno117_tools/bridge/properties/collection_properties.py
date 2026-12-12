"""AnnoCollectionProperties: Collection.anno, the data path of a library cache collection (docs/architecture.md)."""

from __future__ import annotations

import bpy
from bpy.props import StringProperty


class AnnoCollectionProperties(bpy.types.PropertyGroup):
    __annotations__ = {
        "data_path": StringProperty(name="Data Path", default=""),
    }


BPY_CLASSES = (AnnoCollectionProperties,)
REGISTER_PRIORITY = 10
