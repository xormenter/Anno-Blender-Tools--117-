"""Writes a moved object's transform into the ORIENTATION bound under its asset's condition state at once.

Objects bound to no ORIENTATION (dummies, parts without a Transformer list) are left alone. A move under a state
without an ORIENTATION of its own goes into the one that applies (usually the base); the Element panel's "Add
transform for this state" button gives the state its own ORIENTATION first.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any

import bpy

from .. import kinds
from ..error_log import report_error
from ..mapping.condition_state import (
    animation_driven,
    guarded,
    moved_off_binding,
    preview_applying,
    sync_from_object,
)
from .dispatcher import Buckets, subscribe, unsubscribe

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 60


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


def on_updates(object_updates: Iterable[Any]) -> None:
    """Write the transforms of the moved objects back."""
    if guarded() or playing():
        return
    for update in object_updates:
        try:
            if update.is_updated_transform:
                on_moved(update.id.original)
        except Exception:
            report_error("condition write-back failed", once=True, logger=log)


def _dispatched(buckets: Buckets) -> None:
    on_updates(buckets.get(bpy.types.Object, ()))


def register_extra() -> None:
    """Subscribe to the update dispatcher."""
    subscribe(__name__, (bpy.types.Object,), _dispatched)


def unregister_extra() -> None:
    """Remove the subscription."""
    unsubscribe(__name__)
