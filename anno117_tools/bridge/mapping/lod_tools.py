"""Loading and switching the LOD meshes of a model object (T26)."""

from __future__ import annotations

import logging

import bpy

from ...core.domain.data_path import DataPath
from .model_mesh_flow import MeshLoadContext, get_rdm_mesh

log = logging.getLogger(__name__)


def load_lods(obj: bpy.types.Object, ctx_like: MeshLoadContext) -> int:
    """Build every LOD mesh of ``obj`` that is not loaded yet (cached per rdm); returns how many were added."""
    added = 0
    for item in obj.anno.model.lods:
        if item.mesh is not None or not item.data_path:
            continue
        mesh = get_rdm_mesh(DataPath.of(str(item.data_path)), str(item.data_path), ctx_like)
        if mesh is not None:
            item.mesh = mesh
            added += 1
    return added


def set_active_lod(obj: bpy.types.Object, lod: int) -> bool:
    """Swap ``obj.data`` to the mesh of ``lod`` keeping the object's material slots; False if it is not loaded."""
    model = obj.anno.model
    target = next((i for i in model.lods if int(i.lod) == lod and i.mesh is not None), None)
    if target is None:
        return False
    keep = [(s.material, s.link) for s in obj.material_slots]
    if obj.data != target.mesh:
        obj.data = target.mesh
    mesh = obj.data
    while len(mesh.materials) < len(keep):
        mesh.materials.append(None)
    for slot, (material, _link) in zip(obj.material_slots, keep, strict=False):
        slot.link = "OBJECT"
        slot.material = material
    model.active_lod = lod
    return True
