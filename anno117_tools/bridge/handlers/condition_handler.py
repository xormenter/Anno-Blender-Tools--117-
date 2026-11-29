"""Writes a moved object's transform into the ORIENTATION bound under its asset's condition state at once.

A move under a non-zero state that would change the base pose (Conditions 0), or that has no ORIENTATION yet, is
not written; it asks instead (``anno.condition_pose_choice``) whether to edit the base pose or add one for the state.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import bpy
from bpy.app.handlers import persistent

from .. import kinds
from ..mapping.condition_state import guarded, moved_off_binding, needs_prompt, sync_from_object

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 60
_MARK = "_anno_condition_handler"
_PENDING_KEY = "anno117_condition_prompt_pending"
_RETRY = 0.3


def _pending() -> set[str]:
    namespace = bpy.app.driver_namespace
    found = namespace.get(_PENDING_KEY)
    if not isinstance(found, set):
        found = set()
        namespace[_PENDING_KEY] = found
    return found


def _prompt_later(name: str) -> None:
    pending = _pending()
    if name in pending:
        return
    pending.add(name)

    def ask() -> float | None:
        try:
            wm = bpy.context.window_manager
            window = wm.windows[0] if wm is not None and len(wm.windows) else None
            if window is None:
                pending.discard(name)
                return None
            if len(getattr(window, "modal_operators", ())):  # still dragging: ask once the move is done
                return _RETRY
            pending.discard(name)
            if name in bpy.data.objects:
                with bpy.context.temp_override(window=window, screen=window.screen):
                    bpy.ops.anno.condition_pose_choice("INVOKE_DEFAULT", object_name=name)
        except Exception:
            pending.discard(name)
            log.exception("condition pose prompt for %s failed", name)
        return None

    bpy.app.timers.register(ask, first_interval=_RETRY)


def on_moved(obj: Any) -> None:
    """``obj`` (an original object) was transformed."""
    if str(obj.anno.kind) in (kinds.NONE, kinds.ASSET) or not obj.anno.element.spec:
        return
    if not moved_off_binding(obj):
        return
    if needs_prompt(obj) and not bpy.app.background:
        _prompt_later(obj.name)
        return
    sync_from_object(obj)


def _make_depsgraph_handler() -> Callable[..., None]:
    @persistent  # type: ignore[untyped-decorator]
    def anno_condition_depsgraph(_scene: Any, depsgraph: Any) -> None:
        if guarded():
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
