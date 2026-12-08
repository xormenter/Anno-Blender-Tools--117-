"""AnnoParticleMaterialEdit: one ``Materials/Material`` of an edited ``.rdp`` (Object.anno.particle.materials)."""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty

from .particle_edit_update import particle_changed

_VIEW_ALIGNED = (
    ("1", "Camera", "The sprite faces the camera (billboard)"),
    ("0", "World", "The sprite keeps its recorded rotation"),
)


class AnnoParticleMaterialEdit(bpy.types.PropertyGroup):
    __annotations__ = {
        "additive": BoolProperty(
            name="Additive", description="Add the sprite's light instead of blending", update=particle_changed
        ),
        "view_aligned": EnumProperty(name="Facing", items=_VIEW_ALIGNED, default="1", update=particle_changed),
        "view_aligned_raw": IntProperty(name="Facing In File", default=1),
        "color_boost": FloatProperty(
            name="Color Boost",
            min=0.0,
            soft_max=29.0,
            description="HDR brightness of the sprite",
            update=particle_changed,
        ),
        "has_texture": BoolProperty(name="Has Own Texture", default=False),
        "texture": StringProperty(
            name="Texture", description="This material's own texture (MovieTexPath)", update=particle_changed
        ),
    }


BPY_CLASSES = (AnnoParticleMaterialEdit,)
REGISTER_PRIORITY = 5
