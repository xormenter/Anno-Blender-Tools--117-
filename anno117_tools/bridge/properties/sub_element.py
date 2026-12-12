"""AnnoSubElement: one non-object element, flattened into its owner's sub_elements (docs/architecture.md)."""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, CollectionProperty, IntProperty, StringProperty

from .field_item import AnnoFieldItem
from .raw_item import AnnoRawItem


class AnnoSubElement(bpy.types.PropertyGroup):
    __annotations__ = {
        "spec": StringProperty(name="Spec", default=""),
        "uid": StringProperty(name="UID", default=""),
        "list_key": StringProperty(name="List Key", default=""),
        "parent": IntProperty(name="Parent", default=-1),
        "fields": CollectionProperty(name="Fields", type=AnnoFieldItem),
        "raw": CollectionProperty(name="Raw", type=AnnoRawItem),
        "order": StringProperty(name="Order", default=""),
        "has_text": BoolProperty(name="Has Text", default=False),
        "text": StringProperty(name="Text", default=""),
    }


BPY_CLASSES = (AnnoSubElement,)
REGISTER_PRIORITY = 2
