"""Helpers shared by the fix-its (not a fix module: it has no ``FIXES``)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import bpy

from ....core.errors import AnnoError

if TYPE_CHECKING:
    from bpy.types import Context, Object

    from ....core.validation.issue import Issue


def object_of(context: Context, issue: Issue) -> Object:
    """The object whose element uid is ``issue.element_uid``; ``AnnoError`` when it cannot be found."""
    uid = issue.element_uid
    if not uid:
        raise AnnoError("The issue has no object")
    for obj in context.scene.objects:
        if str(obj.anno.element.uid) == uid:
            return obj
    for obj in bpy.data.objects:
        if str(obj.anno.element.uid) == uid:
            return obj
    raise AnnoError("The object of this issue was not found", uid=uid)
