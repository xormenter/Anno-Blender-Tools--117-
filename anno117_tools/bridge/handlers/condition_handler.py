"""Writes a moved object's transform into the ORIENTATION bound under its asset's condition state at once.

Objects bound to no ORIENTATION (dummies, parts without a Transformer list) are left alone. A move under a state
without an ORIENTATION of its own goes into the one that applies (usually the base); the Element panel's "Add
transform for this state" button gives the state its own ORIENTATION first.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import bpy
from bpy.app.handlers import persistent

from .. import kinds
from ..mapping.condition_state import (
    animation_driven,
    guarded,
    moved_off_binding,
    preview_applying,
    sync_from_object,
)

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 60
_MARK = "_anno_condition_handler"


def playing() -> bool:
    screen = getattr(bpy.context, "screen", None)
    return bool(screen is not None and screen.is_animation_playing) or preview_applying()


def on_moved(obj: Any) -> None:
    """``obj`` (an original object) was transformed."""
    if animation_driven(obj):
        return
    if str(obj.anno.kind) in (kinds.NONE, kinds.ASSET) or not obj.anno.element.spec:
        return
    if int(obj.anno.transform_index) < 0 or not moved_off_binding(obj):
        return
    sync_from_object(obj)


def _make_depsgraph_handler() -> Callable[..., None]:
    @persistent  # type: ignore[untyped-decorator]
    def anno_condition_depsgraph(_scene: Any, depsgraph: Any) -> None:
        if guarded() or playing():
            return
        for update in depsgraph.updates:
            try:
                if update.is_updated_transform and isinstance(update.id, bpy.types.Object):
                    on_moved(update.id.original)
            except Exception:
                log.exception("condition write-back failed")

    setattr(anno_condition_depsgraph, _MARK, True)
    return anno_condition_depsgraph


def register_extra() -> None:
    unregister_extra()
    bpy.app.handlers.depsgraph_update_post.append(_make_depsgraph_handler())


def unregister_extra() -> None:
    handlers = bpy.app.handlers.depsgraph_update_post
    for handler in [h for h in handlers if getattr(h, _MARK, False)]:
        handlers.remove(handler)
