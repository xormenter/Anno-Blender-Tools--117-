"""ModelMapper: MODEL parts as mesh objects with materials and LODs (T26)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import bpy

from ...core.domain.element import Element
from ...core.geometry.skeleton import Skeleton
from ...core.validation.issue import Severity
from .. import kinds
from ..animation.new_clips import clip_files
from ..materials.material_builder import MaterialBuilder
from ..mesh.armature_builder import bone_name, build_armature
from .bone_link import extract_bone_link
from .extract_context import AnimationExport
from .material_slots import build_material_slots, extract_material_slots
from .model_mesh_flow import build_model_object, export_model_mesh, read_content, resolve_model_path
from .part_mapper import asset_root_of
from .transform_binding import apply_transform, extract_transform

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext


log = logging.getLogger(__name__)


def _skeleton_of(element: Element, ctx: BuildContext) -> Skeleton | None:
    name = element.value("FileName")
    path = resolve_model_path(name if isinstance(name, str) else "", ctx.fs)
    if path is None:
        return None
    content = read_content(path, ctx)
    index = content.meshes[0].skeleton_index
    if index is None or index >= len(content.skeletons) or not content.skeletons[index].joints:
        return None
    return content.skeletons[index]


def _make_armature(mesh_obj: bpy.types.Object, element: Element, ctx: BuildContext) -> bpy.types.Object:
    """Turn a skinned mesh object into armature (kind MODEL, holds the element) + child mesh (kind NONE)."""
    skeleton = _skeleton_of(element, ctx)
    if skeleton is None:
        raise ValueError("skinned mesh without a usable skeleton")
    base = mesh_obj.name
    mesh_obj.name = ctx.unique_name(base + "_mesh")
    arm = build_armature(skeleton, base, ctx.collection)
    ctx.track(arm)
    ctx.track(arm.data)
    arm.parent = mesh_obj.parent
    arm.anno.kind = mesh_obj.anno.kind
    arm.anno.model.skinned = True
    arm.anno.model.active_lod = mesh_obj.anno.model.active_lod
    for lod in mesh_obj.anno.model.lods:
        item = arm.anno.model.lods.add()
        item.lod, item.data_path, item.mesh = lod.lod, lod.data_path, lod.mesh
    mesh_obj.anno.model.lods.clear()
    mesh_obj.anno.kind = kinds.NONE
    mesh_obj.anno.list_key = ""
    mesh_obj.parent = arm
    mesh_obj.matrix_parent_inverse.identity()
    modifier = mesh_obj.modifiers.new("Armature", "ARMATURE")
    modifier.object = arm
    names = {v.name for v in mesh_obj.vertex_groups}
    missing = names - {bone_name(j) for j in skeleton.joints}
    if missing:
        log.warning("vertex groups without a bone: %s", sorted(missing))
    return arm


class ModelMapper:
    """rdm -> mesh object (one Mesh per rdm), Materials -> object-linked slots, LODs listed in ``anno.model``."""

    kind: str = kinds.MODEL
    spec_names: tuple[str, ...] = ("MODEL",)
    native_fields: frozenset[str] = frozenset({"AABBMin", "AABBMax"})
    object_lists: tuple[str, ...] = ()
    default_name: str = "MODEL"

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        obj = build_model_object(element, parent, ctx, self.kind, self.default_name)
        mesh_obj = obj
        if obj.anno.model.skinned:
            try:
                obj = _make_armature(mesh_obj, element, ctx)
            except Exception as exc:
                log.exception("cannot build armature for %s", mesh_obj.name)
                ctx.add_issue(
                    Severity.WARNING,
                    "mesh.armature_failed",
                    f"Cannot build the skeleton of {mesh_obj.name}: {exc}",
                    uid=element.uid,
                )
                obj = mesh_obj
        ctx.store(element, obj.anno.element, skip_lists=("Materials",))
        apply_transform(obj, element, asset_root_of(parent), ctx)
        build_material_slots(mesh_obj, element, ctx, MaterialBuilder())
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        element = ctx.load(obj.anno.element)
        element = extract_transform(obj, element, asset_root_of(obj), ctx)
        element = extract_bone_link(obj, element)
        mesh_obj = obj
        if obj.type == "ARMATURE":
            mesh_obj = next((c for c in obj.children if c.type == "MESH" and c.anno.kind == kinds.NONE), obj)
            mesh_obj.anno.model.skinned = True
        element = export_model_mesh(mesh_obj, element, ctx)
        if obj.type == "ARMATURE":
            for path, data in clip_files(obj, bpy.context.scene):
                ctx.animation_exports.append(AnimationExport(path, data))
        return extract_material_slots(mesh_obj, element, ctx, MaterialBuilder())


MAPPERS: tuple[ModelMapper, ...] = (ModelMapper(),)
