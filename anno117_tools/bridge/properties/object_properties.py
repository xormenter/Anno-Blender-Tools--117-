"""AnnoObjectProperties: Object.anno, the Blender-side state of one scene object (docs/architecture.md)."""

from __future__ import annotations

import logging
from typing import Any

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, PointerProperty, StringProperty

from ..kinds import ALL_KINDS, NONE
from .asset_properties import AnnoAssetProperties
from .element_data import AnnoElementData
from .model_properties import AnnoModelProperties
from .particle_edit_properties import AnnoParticleEdit

_KIND_ITEMS = tuple((kind, kind, "") for kind in ALL_KINDS)
log = logging.getLogger(__name__)


def _dye_changed(self: bpy.types.PropertyGroup, _context: Any) -> None:
    """Write the dye variation as the custom property the material's Attribute nodes read, on the object and every
    object below it (a skinned model draws its child mesh, an asset root sets its whole tree)."""
    try:
        from ..materials.preview_node_group_factory import DYE_ATTRIBUTE

        obj = self.id_data
        value = int(self.dye_variation)
        for target in (obj, *obj.children_recursive):
            if target.get(DYE_ATTRIBUTE) != value:
                target[DYE_ATTRIBUTE] = value
            if target is not obj and target.anno.dye_variation != value:
                target.anno["dye_variation"] = value  # no update cascade: the loop already covers it
            target.update_tag()
    except Exception:
        log.exception("dye variation could not be applied")


class AnnoObjectProperties(bpy.types.PropertyGroup):
    __annotations__ = {
        "kind": EnumProperty(name="Kind", items=_KIND_ITEMS, default=NONE),
        "list_key": StringProperty(name="List Key", default=""),
        "order": IntProperty(name="Order", default=0),
        "element": PointerProperty(name="Element", type=AnnoElementData),
        "transform_index": IntProperty(name="Transform Index", default=-1),
        "condition_hidden": BoolProperty(name="Hidden By Condition State", default=False),
        "sequence_hidden": BoolProperty(name="Hidden By Sequence Preview", default=False),
        "model": PointerProperty(name="Model", type=AnnoModelProperties),
        "asset": PointerProperty(name="Asset", type=AnnoAssetProperties),
        "particle": PointerProperty(name="Particle Effect", type=AnnoParticleEdit),
        "dye_variation": IntProperty(
            name="Dye Variation",
            min=0,
            max=63,
            default=0,
            description="Multi-dye palette column (clothing / hair colours) of this object and the objects below it",
            update=_dye_changed,
        ),
    }


BPY_CLASSES = (AnnoObjectProperties,)
REGISTER_PRIORITY = 10
