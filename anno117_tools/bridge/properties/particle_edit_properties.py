"""AnnoParticleEdit: Object.anno.particle, the editable values of the ``.rdp`` a particle Empty plays.

Filled from the file when the effect is built (``particle_editing.init_edit``); every change rebuilds the
viewport preview at once. ``particle_editing.edit_of`` turns the values into an ``RdpEdit``.
"""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, CollectionProperty, FloatProperty, FloatVectorProperty, StringProperty

from .particle_edit_update import particle_changed
from .particle_material_edit import AnnoParticleMaterialEdit


class AnnoParticleEdit(bpy.types.PropertyGroup):
    __annotations__ = {
        "initialized": BoolProperty(name="Initialized", default=False),
        "source": StringProperty(name="Source", description="Data path of the original .rdp"),
        "source_dir": StringProperty(
            name="Source Folder", description="Folder the source is read from when outside the mod and game folders"
        ),
        "frame_time": FloatProperty(
            name="Frame Time (ms)",
            min=1.0,
            soft_max=200.0,
            precision=3,
            description="Milliseconds per recorded frame (smaller plays faster)",
            update=particle_changed,
        ),
        "looped": BoolProperty(name="Looped", description="The effect repeats in game", update=particle_changed),
        "texture": StringProperty(
            name="Texture",
            description="Sprite texture of the materials without their own (TexturePath)",
            update=particle_changed,
        ),
        "size": FloatProperty(
            name="Size",
            default=1.0,
            min=0.001,
            soft_max=10.0,
            description="Scale every sprite",
            update=particle_changed,
        ),
        "spread": FloatProperty(
            name="Spread",
            default=1.0,
            min=0.001,
            soft_max=10.0,
            description="Scale every position around the effect's centre",
            update=particle_changed,
        ),
        "offset": FloatVectorProperty(
            name="Offset",
            size=3,
            subtype="TRANSLATION",
            description="Move the whole effect (Anno space: x, y up, z)",
            update=particle_changed,
        ),
        "tint": FloatVectorProperty(
            name="Tint",
            size=4,
            subtype="COLOR",
            min=0.0,
            soft_max=1.0,
            default=(1.0, 1.0, 1.0, 1.0),
            description="Multiply every particle colour and alpha (baked into the file)",
            update=particle_changed,
        ),
        "materials": CollectionProperty(type=AnnoParticleMaterialEdit),
    }


BPY_CLASSES = (AnnoParticleEdit,)
REGISTER_PRIORITY = 6
