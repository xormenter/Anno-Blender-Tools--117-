"""Transform locks for objects whose own location / rotation / scale is not a value of the game file."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import bpy


def lock_transform(obj: bpy.types.Object) -> None:
    """Lock the object-mode transform of a group, or of an object whose data is edited in Edit Mode."""
    obj.lock_location = (True, True, True)
    obj.lock_rotation = (True, True, True)
    obj.lock_rotation_w = True
    obj.lock_scale = (True, True, True)
