from __future__ import annotations

import bpy

from anno117_tools.bridge.mapping.transform_locks import lock_transform


def test_lock_transform_locks_every_channel() -> None:
    obj = bpy.data.objects.new("locked", None)
    try:
        lock_transform(obj)
        assert tuple(obj.lock_location) == tuple(obj.lock_rotation) == tuple(obj.lock_scale) == (True, True, True)
        assert obj.lock_rotation_w
    finally:
        bpy.data.objects.remove(obj)
