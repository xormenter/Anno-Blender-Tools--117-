"""BONELINK parenting: a part hangs on a joint of another model's skeleton (D4, T28).

``BoneHash`` is the FNV-1a 32 hash of the joint name; the part is parented to the matching bone with its world
matrix kept as built from its ORIENTATION_TRANSFORM (the cfg transform of a bone-linked part is applied in the asset
frame in this version; not verified against the engine, see the T28 report).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import TYPE_CHECKING

import bpy

from ...core.domain.element import Element, ElementRef, FieldValue
from ...core.geometry.fnv import fnv1a32
from ...core.validation.issue import Severity

if TYPE_CHECKING:
    from .build_context import BuildContext

__all__ = ["BONELINK", "apply_bone_link", "extract_bone_link", "find_bone_link", "fnv1a32"]

log = logging.getLogger(__name__)

BONELINK = "BONELINK_TRANSFORM"


def find_bone_link(element: Element) -> Element | None:
    """The first BONELINK_TRANSFORM of ``element``'s transformer list, or None."""
    return next((t for t in element.items("Transformer") if t.spec == BONELINK), None)


def _bone_names(armature: bpy.types.Object) -> dict[int, str]:
    data = armature.data
    if not isinstance(data, bpy.types.Armature):
        return {}
    return {fnv1a32(bone.name.encode("utf-8")): bone.name for bone in data.bones}


def _target(
    link: Element, models_by_index: Sequence[bpy.types.Object | None], ctx: BuildContext
) -> bpy.types.Object | None:
    ref = link.value("ModelID")
    if isinstance(ref, ElementRef):
        if ref.target_uid is not None:
            return ctx.objects_by_uid.get(ref.target_uid)
        index = ref.unresolved_index
    elif isinstance(ref, int):
        index = ref
    else:
        return None
    if index is None or not 0 <= index < len(models_by_index):
        return None
    return models_by_index[index]


def apply_bone_link(
    obj: bpy.types.Object,
    element: Element,
    models_by_index: Sequence[bpy.types.Object | None],
    ctx: BuildContext,
) -> bool:
    """Parent ``obj`` to the bone named by its BONELINK_TRANSFORM. Returns True when parented.

    No BONELINK, or the target is not an armature, or no bone matches ``BoneHash``: nothing is parented (the
    hash stays in the element) and the WARNING ``bonelink.unknown_bone`` is recorded (not for a missing BONELINK).
    """
    link = find_bone_link(element)
    if link is None:
        return False
    hash_value = link.value("BoneHash")
    if not isinstance(hash_value, int):
        return False  # unattached link (no ModelID/BoneHash on disk)
    target = _target(link, models_by_index, ctx)
    name = _bone_names(target).get(hash_value) if target is not None and target.type == "ARMATURE" else None
    if target is None or name is None:
        ctx.add_issue(
            Severity.WARNING,
            "bonelink.unknown_bone",
            f"{obj.name}: no bone with hash {hash_value} on the linked model; not parented",
            uid=element.uid,
        )
        return False
    world = obj.matrix_world.copy()
    obj.parent = target
    obj.parent_type = "BONE"
    obj.parent_bone = name
    bone = target.data.bones[name]
    obj.matrix_parent_inverse = (target.matrix_world @ bone.matrix_local).inverted()
    obj.matrix_world = world
    return True


def extract_bone_link(obj: bpy.types.Object, element: Element) -> Element:
    """Write ``BoneHash`` from the parent bone of a bone-parented ``obj`` (unchanged when it already matches)."""
    link = find_bone_link(element)
    if link is None or obj.parent_type != "BONE" or not obj.parent_bone:
        return element
    new = fnv1a32(obj.parent_bone.encode("utf-8"))
    if link.value("BoneHash") == new:
        return element
    link = link.with_field(FieldValue("BoneHash", new))
    items = tuple(link if t is find_bone_link(element) else t for t in element.items("Transformer"))
    return element.with_items("Transformer", items)
