"""Attaches the PropertyGroups to the ID types (docs/architecture.md). Called by class_registry after registration."""

from __future__ import annotations

import logging

import bpy
from bpy.props import PointerProperty

from .collection_properties import AnnoCollectionProperties
from .image_properties import AnnoImageProperties
from .material_properties import AnnoMaterialProperties
from .mesh_properties import AnnoMeshProperties
from .object_properties import AnnoObjectProperties
from .project_properties import AnnoProjectProperties

log = logging.getLogger(__name__)


def install() -> None:
    """Attach ``anno`` / ``anno_project`` pointer properties to Object, Material, Mesh, Image, Collection, Scene."""
    bpy.types.Object.anno = PointerProperty(type=AnnoObjectProperties)
    bpy.types.Material.anno = PointerProperty(type=AnnoMaterialProperties)
    bpy.types.Mesh.anno = PointerProperty(type=AnnoMeshProperties)
    bpy.types.Image.anno = PointerProperty(type=AnnoImageProperties)
    bpy.types.Collection.anno = PointerProperty(type=AnnoCollectionProperties)
    bpy.types.Scene.anno_project = PointerProperty(type=AnnoProjectProperties)
    log.debug("anno properties installed")


def uninstall() -> None:
    """Remove the pointer properties again. Safe to call when some of them are missing."""
    owners = (
        (bpy.types.Object, "anno"),
        (bpy.types.Material, "anno"),
        (bpy.types.Mesh, "anno"),
        (bpy.types.Image, "anno"),
        (bpy.types.Collection, "anno"),
        (bpy.types.Scene, "anno_project"),
    )
    for owner, attr in owners:
        if hasattr(owner, attr):
            delattr(owner, attr)
    log.debug("anno properties uninstalled")
