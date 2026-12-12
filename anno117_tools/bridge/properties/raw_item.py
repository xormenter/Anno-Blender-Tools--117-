"""AnnoRawItem: one raw (unmapped) child node, stored escaped (docs/architecture.md)."""

from __future__ import annotations

import bpy
from bpy.props import StringProperty


class AnnoRawItem(bpy.types.PropertyGroup):
    __annotations__ = {
        "data": StringProperty(name="Raw Data", default=""),
    }


BPY_CLASSES = (AnnoRawItem,)
REGISTER_PRIORITY = 0
