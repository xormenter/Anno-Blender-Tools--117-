"""Frame-change and load hooks of the sequence preview (14 §4.2, §4.3)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import bpy
from bpy.app.handlers import persistent

from ..animation.preview_driver import on_frame, on_load, on_playback_stop

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 60
_MARK = "_anno_sequence_handler"


def _make(target: Callable[[Any], None], name: str) -> Callable[..., None]:
    @persistent  # type: ignore[untyped-decorator]
    def handler(scene: Any, *_args: Any) -> None:
        try:
            target(scene)
        except Exception:
            log.exception("sequence %s handler failed", name)

    setattr(handler, _MARK, True)
    return handler


def register_extra() -> None:
    unregister_extra()
    bpy.app.handlers.frame_change_post.append(_make(on_frame, "frame"))
    bpy.app.handlers.load_post.append(_make(on_load, "load"))
    bpy.app.handlers.animation_playback_post.append(_make(on_playback_stop, "playback stop"))


def unregister_extra() -> None:
    for handlers in (
        bpy.app.handlers.frame_change_post,
        bpy.app.handlers.load_post,
        bpy.app.handlers.animation_playback_post,
    ):
        for handler in [h for h in handlers if getattr(h, _MARK, False)]:
            handlers.remove(handler)
