"""Sync from a sidebar list row to the viewport: picking a row selects the objects it stands for (18 step 2)."""

from __future__ import annotations

import logging
from typing import Any

from ..animation.sequence_rows import ANIMATION, ANIMATIONS_LIST, TARGET_KEYS, TRACK, TRACK_ELEMENT
from .field_access import find_field

log = logging.getLogger(__name__)


def select_objects(context: Any, objects: list[Any]) -> bool:
    """Select exactly ``objects`` in the view layer and make the first one active; False when none is selectable."""
    view_layer = getattr(context, "view_layer", None)
    wanted = [o for o in objects if o is not None]
    if view_layer is None or not wanted:
        return False
    for obj in view_layer.objects:
        if obj.select_get(view_layer=view_layer):
            obj.select_set(False, view_layer=view_layer)
    shown = []
    for obj in wanted:
        try:
            obj.select_set(True, view_layer=view_layer)
        except RuntimeError:  # not in this view layer (hidden collection, other scene)
            continue
        shown.append(obj)
    if shown:
        view_layer.objects.active = shown[0]
    return bool(shown)


def track_targets(subs: Any, track: int) -> list[Any]:
    """The objects the elements of the track at ``track`` point to (``ModelID`` / ``ParticleID``), in order."""
    if not 0 <= track < len(subs) or str(subs[track].spec) != TRACK:
        return []
    found: list[Any] = []
    for sub in subs:
        if str(sub.spec) != TRACK_ELEMENT or int(sub.parent) != track:
            continue
        for key in TARGET_KEYS:
            item = find_field(sub.fields, key)
            if item is not None and item.ref_object is not None and item.ref_object not in found:
                found.append(item.ref_object)
    return found


def is_clip(sub: Any) -> bool:
    """True for a top-level ANIMATION config of a model (one row of the Animations list)."""
    return str(sub.spec) == ANIMATION and str(sub.list_key) == ANIMATIONS_LIST and int(sub.parent) == -1


def on_active_track(self: Any, context: Any) -> None:
    """The Tracks list row changed: select what the track's elements point to."""
    try:
        root = self.id_data
        select_objects(context, track_targets(root.anno.element.sub_elements, int(self.active_track_index)))
    except Exception:
        log.exception("selecting the objects of the active track failed")


def on_animation_model(self: Any, context: Any) -> None:
    """The model picked in the Animations panel changed: select it."""
    try:
        if self.animation_model is not None:
            select_objects(context, [self.animation_model])
    except Exception:
        log.exception("selecting the animation model failed")


def on_active_clip(self: Any, context: Any) -> None:
    """The Animations list row changed: select the model that owns the list."""
    try:
        select_objects(context, [self.id_data])
    except Exception:
        log.exception("selecting the model of the active clip failed")
