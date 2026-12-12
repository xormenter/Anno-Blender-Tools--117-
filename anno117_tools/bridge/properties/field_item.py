"""AnnoFieldItem: one FieldValue of an element (docs/architecture.md)."""

from __future__ import annotations

import logging

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)

from ...core.schema.field_spec import FieldKind
from .. import kinds
from .field_access import MAX_VECTOR_COMPONENTS

_KIND_ITEMS = tuple((kind.value, kind.value, "") for kind in FieldKind)
log = logging.getLogger(__name__)


def _on_value_edit(self: bpy.types.PropertyGroup, context: bpy.types.Context) -> None:
    """A value changed: re-apply the condition state if it is a transformer field; recolour a LIGHT object."""
    owner = self.id_data
    try:
        from ..mapping.condition_state import on_field_edit

        on_field_edit(self)
    except Exception:
        log.exception("condition state refresh after field edit failed")
    try:
        owner = self.id_data
        if isinstance(owner, bpy.types.Object) and str(owner.anno.kind) == kinds.FEEDBACK_GROUP:
            from ..feedback.actor_driver import schedule_resim
            from ..mapping.condition_state import asset_root

            schedule_resim(asset_root(owner))
    except Exception:
        log.exception("feedback re-sim after field edit failed")
    try:
        if isinstance(owner, bpy.types.Object) and owner.type == "LIGHT":
            from ..mapping.light_color import refresh_light

            refresh_light(owner, context.scene)
    except Exception:
        log.exception("light colour refresh after field edit failed")


class AnnoFieldItem(bpy.types.PropertyGroup):
    # Class-body dict (not annotation syntax): `from __future__ import annotations` would turn
    # annotations into strings, which bpy cannot register.
    __annotations__ = {
        "name": StringProperty(name="Key", default=""),
        "kind": EnumProperty(name="Kind", items=_KIND_ITEMS, default=FieldKind.STRING.value),
        "int_value": IntProperty(name="Int", default=0, update=_on_value_edit),
        "int_as_text": BoolProperty(name="Int As Text", default=False),
        "float_value": FloatProperty(name="Float", default=0.0, update=_on_value_edit),
        "vector_value": FloatVectorProperty(
            name="Vector", size=MAX_VECTOR_COMPONENTS, default=(0.0,) * MAX_VECTOR_COMPONENTS, update=_on_value_edit
        ),
        "vector_mask": IntProperty(name="Vector Mask", default=0),
        "vector_len": IntProperty(name="Vector Length", default=0),
        "string_value": StringProperty(name="Value", default=""),
        "text_override": StringProperty(name="Text Override", default=""),
        "ref_object": PointerProperty(name="Reference", type=bpy.types.Object),
        "ref_unresolved": BoolProperty(name="Unresolved", default=False),
        "ref_unresolved_index": IntProperty(name="Unresolved Index", default=0),
        "ref_unresolved_name": StringProperty(name="Unresolved Name", default=""),
        "image": PointerProperty(name="Image", type=bpy.types.Image),
    }


BPY_CLASSES = (AnnoFieldItem,)
REGISTER_PRIORITY = 0
