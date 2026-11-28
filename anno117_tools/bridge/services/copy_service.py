"""Copying objects between assets and uid hygiene for duplicated objects (kitbashing support)."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Iterator
from typing import Any

import bpy

from ...core.domain.uid import new_uid
from ...core.validation.issue import Severity
from .. import kinds

log = logging.getLogger(__name__)

_INFO_KINDS = frozenset({kinds.IFO_BOX, kinds.IFO_POLYGON, kinds.IFO_HEIGHTMAP})
_FEEDBACK_KINDS = frozenset({kinds.DUMMY, kinds.DUMMY_GROUP})


def iter_element_datas(obj: bpy.types.Object) -> Iterator[Any]:
    """The object's ``AnnoElementData`` followed by each of its ``AnnoSubElement`` entries."""
    data = obj.anno.element
    yield data
    yield from data.sub_elements


def iter_ref_items(obj: bpy.types.Object) -> Iterator[Any]:
    """All ``AnnoFieldItem`` of the object's element and sub-elements whose ``ref_object`` is set."""
    for data in iter_element_datas(obj):
        for item in data.fields:
            if item.ref_object is not None:
                yield item


def assign_fresh_uids(obj: bpy.types.Object) -> None:
    """Give the object's element and all its sub-elements new uids."""
    for data in iter_element_datas(obj):
        data.uid = new_uid()


def remap_refs(copies: Iterable[bpy.types.Object], mapping: dict[bpy.types.Object, bpy.types.Object]) -> None:
    """Point references of ``copies`` that target a key of ``mapping`` at the mapped object."""
    for obj in copies:
        for item in iter_ref_items(obj):
            target = mapping.get(item.ref_object)
            if target is not None:
                item.ref_object = target


def copy_to_asset(objects: Iterable[bpy.types.Object], target_root: bpy.types.Object) -> list[bpy.types.Object]:
    """Duplicate ``objects`` (plus their children) into the asset ``target_root``.

    World transforms are kept, uids are fresh, references inside the copied set point at the copies and references
    leaving the set are reported as ``copy.external_ref`` issues. Returns the copies of the top-level objects.
    """
    if target_root.anno.kind != kinds.ASSET:
        raise ValueError(f"{target_root.name} is not an asset root")
    originals = _expand(objects)
    if not originals:
        return []
    collection = target_root.users_collection[0] if target_root.users_collection else bpy.context.scene.collection
    mapping: dict[bpy.types.Object, bpy.types.Object] = {}
    meshes: dict[bpy.types.Mesh, bpy.types.Mesh] = {}
    for obj in originals:
        copy = obj.copy()
        if isinstance(obj.data, bpy.types.Mesh):
            copy.data = meshes.setdefault(obj.data, obj.data.copy())
        collection.objects.link(copy)
        mapping[obj] = copy
    tops: list[bpy.types.Object] = []
    for obj in originals:
        copy = mapping[obj]
        world = obj.matrix_world.copy()
        if obj.parent in mapping:
            copy.parent = mapping[obj.parent]
        else:
            copy.parent = _group_for(obj, target_root, collection)
            copy.matrix_parent_inverse.identity()
            tops.append(copy)
        copy.matrix_world = world
        assign_fresh_uids(copy)
        for lod in copy.anno.model.lods:
            if lod.mesh in meshes:
                lod.mesh = meshes[lod.mesh]
    remap_refs(mapping.values(), mapping)
    _report_external(mapping)
    return tops


def _expand(objects: Iterable[bpy.types.Object]) -> list[bpy.types.Object]:
    """The objects plus all descendants, unique, parents before children; asset roots are skipped."""
    seen: dict[bpy.types.Object, None] = {}
    queue = list(objects)
    while queue:
        obj = queue.pop(0)
        if obj in seen or obj.anno.kind == kinds.ASSET:
            continue
        seen[obj] = None
        queue.extend(obj.children)
    return list(seen)


def _group_for(obj: bpy.types.Object, root: bpy.types.Object, collection: bpy.types.Collection) -> bpy.types.Object:
    kind = obj.anno.kind
    if kind in _INFO_KINDS:
        return _find_or_create_group(root, collection, kinds.INFO_GROUP, "Info", "IFO_FILE")
    if kind in _FEEDBACK_KINDS:
        return _find_or_create_group(root, collection, kinds.FEEDBACK_GROUP, "Feedback", "FC_FILE")
    return root


def _find_or_create_group(
    root: bpy.types.Object, collection: bpy.types.Collection, kind: str, name: str, spec: str
) -> bpy.types.Object:
    for child in root.children:
        if child.anno.kind == kind:
            return child
    group = bpy.data.objects.new(name, None)
    collection.objects.link(group)
    group.parent = root
    group.anno.kind = kind
    group.anno.element.spec = spec
    group.anno.element.uid = new_uid()
    return group


def _report_external(mapping: dict[bpy.types.Object, bpy.types.Object]) -> None:
    copies = set(mapping.values())
    issues = bpy.context.scene.anno_project.issues
    for copy in mapping.values():
        for item in iter_ref_items(copy):
            if item.ref_object in copies:
                continue
            message = f"{copy.name}: field {item.name} references {item.ref_object.name}, which was not copied"
            log.warning(message)
            row = issues.add()
            row.severity = Severity.WARNING.name
            row.code = "copy.external_ref"
            row.message = message
            row.element_uid = str(copy.anno.element.uid)
