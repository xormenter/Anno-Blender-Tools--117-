"""AnnoElementData: one Element owned by an ID datablock (docs/architecture.md)."""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, CollectionProperty, StringProperty

from .field_item import AnnoFieldItem
from .raw_item import AnnoRawItem
from .sub_element import AnnoSubElement


class AnnoElementData(bpy.types.PropertyGroup):
    __annotations__ = {
        "spec": StringProperty(name="Spec", default=""),
        "uid": StringProperty(name="UID", default=""),
        "fields": CollectionProperty(name="Fields", type=AnnoFieldItem),
        "raw": CollectionProperty(name="Raw", type=AnnoRawItem),
        "order": StringProperty(name="Order", default=""),
        "has_text": BoolProperty(name="Has Text", default=False),
        "text": StringProperty(name="Text", default=""),
        "sub_elements": CollectionProperty(name="Sub Elements", type=AnnoSubElement),
    }


BPY_CLASSES = (AnnoElementData,)
REGISTER_PRIORITY = 5
