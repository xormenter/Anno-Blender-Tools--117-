"""BONELINK parenting: a part hangs on a joint of another model's skeleton (D4, T28).

``BoneHash`` is the FNV-1a 32 hash of the joint name. The ORIENTATION_TRANSFORM of a bone-linked part is relative to
the joint (its offsets are a few cm: the hand holding a tool), so the part's ``matrix_basis`` is that transform and its
parent inverse cancels the bone length (Blender parents to the bone's tail, the joint is its head).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import TYPE_CHECKING

import bpy
from mathutils import Matrix

from ...core.domain.element import Element, ElementRef, FieldValue
from ...core.geometry.coordinate_system import transform_to_blender_matrix
from ...core.geometry.fnv import fnv1a32
from ...core.validation.issue import Severity
from .transform_binding import orientation_matches, transform_of

if TYPE_CHECKING:
    from .build_context import BuildContext

__all__ = [
    "BONELINK",
    "apply_bone_link",
    "bone_name_for_hash",
    "extract_bone_link",
    "find_bone_link",
    "fnv1a32",
    "joint_parented",
    "set_joint_local",
]

log = logging.getLogger(__name__)

BONELINK = "BONELINK_TRANSFORM"


def find_bone_link(element: Element) -> Element | None:
    """The first BONELINK_TRANSFORM of ``element``'s transformer list, or None."""
    return next((t for t in element.items("Transformer") if t.spec == BONELINK), None)


def joint_parented(obj: bpy.types.Object) -> bool:
    """Whether ``obj`` hangs on a bone of an armature (its transform is then relative to that joint)."""
    parent = obj.parent
    return parent is not None and obj.parent_type == "BONE" and bool(obj.parent_bone) and parent.type == "ARMATURE"


def set_joint_local(obj: bpy.types.Object, local: Matrix) -> None:
    """Place a bone-parented ``obj`` at ``local`` in its joint's frame (the bone's head, posed or not)."""
    bone = obj.parent.data.bones.get(obj.parent_bone)
    length = bone.length if bone is not None else 0.0
    obj.matrix_parent_inverse = Matrix.Translation((0.0, -length, 0.0))
    obj.matrix_basis = local


def _bone_names(armature: bpy.types.Object) -> dict[int, str]:
    data = armature.data
    if not isinstance(data, bpy.types.Armature):
        return {}
    return {fnv1a32(bone.name.encode("utf-8")): bone.name for bone in data.bones}


def bone_name_for_hash(armature: bpy.types.Object, bone_hash: int) -> str | None:
    """The name of the bone of ``armature`` whose FNV-1a hash is ``bone_hash``."""
    return _bone_names(armature).get(int(bone_hash) & 0xFFFFFFFF)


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
    transformers = element.items("Transformer")
    index = int(obj.anno.transform_index)
    bound = transform_to_blender_matrix(transform_of(transformers[index])) if 0 <= index < len(transformers) else None
    local = Matrix(bound.tolist()) if bound is not None else Matrix.Identity(4)
    obj.parent = target
    obj.parent_type = "BONE"
    obj.parent_bone = name
    set_joint_local(obj, local)
    return True


def extract_bone_link(obj: bpy.types.Object, element: Element) -> Element:
    """Write ``BoneHash`` from the parent bone of a bone-parented ``obj``.

    A part may hold several BONELINKs (one per state, 14 §3.2) and the state switches the parent between their
    joints, so a parent that already matches any link's hash changes nothing. Only a joint the user picked by hand
    is written, into the link that wins under the asset's current state.
    """
    links = [t for t in element.items("Transformer") if t.spec == BONELINK]
    if not links or obj.parent_type != "BONE" or not obj.parent_bone:
        return element
    new = fnv1a32(obj.parent_bone.encode("utf-8"))
    if any(link.value("BoneHash") == new for link in links):
        return element
    from .condition_state import active_of  # a function-level import: condition_state imports this module

    active = active_of(obj)
    winner = links[0]
    for link in links:
        conditions = link.value("Conditions", 0)
        if orientation_matches(conditions if isinstance(conditions, int) else 0, active):
            winner = link
    updated = winner.with_field(FieldValue("BoneHash", new))
    items = tuple(updated if t is winner else t for t in element.items("Transformer"))
    return element.with_items("Transformer", items)
