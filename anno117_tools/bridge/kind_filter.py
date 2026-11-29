"""Viewport filter by Anno kind. Stateless: it reads and writes Blender's own eye (``hide_set``) and ``hide_select``.

``hide_viewport`` is left alone, it belongs to the condition state and the sequence preview. A group's state is
derived from its objects every time, so nothing here can drift from what the Outliner shows.
"""

from __future__ import annotations

import logging
from typing import Any

from .kind_groups import KIND_GROUPS, KindGroup
from .kind_presets import KindPreset

log = logging.getLogger(__name__)

ALL = "ALL"
NONE = "NONE"
MIXED = "MIXED"
EMPTY = "EMPTY"  # the scene has no object of the group


def group_by_key(key: str) -> KindGroup | None:
    """The group with ``key`` (None when unknown)."""
    return next((g for g in KIND_GROUPS if g.key == key), None)


def group_objects(view_layer: Any, group: KindGroup) -> list[Any]:
    """Objects of the view layer whose Anno kind belongs to ``group``."""
    return [o for o in view_layer.objects if str(o.anno.kind) in group.kinds]


def _tri_state(flags: list[bool]) -> str:
    if not flags:
        return EMPTY
    if all(flags):
        return ALL
    return MIXED if any(flags) else NONE


def visibility_state(view_layer: Any, group: KindGroup) -> str:
    """ALL / NONE / MIXED / EMPTY from the eye of the group's objects."""
    return _tri_state([not o.hide_get(view_layer=view_layer) for o in group_objects(view_layer, group)])


def selectable_state(view_layer: Any, group: KindGroup) -> str:
    """ALL / NONE / MIXED / EMPTY from ``hide_select`` of the group's objects."""
    return _tri_state([not o.hide_select for o in group_objects(view_layer, group)])


def set_visible(view_layer: Any, group: KindGroup, visible: bool) -> int:
    """Show or hide every object of ``group`` (eye icon); returns how many were touched."""
    objects = group_objects(view_layer, group)
    for obj in objects:
        obj.hide_set(not visible, view_layer=view_layer)
    return len(objects)


def set_selectable(view_layer: Any, group: KindGroup, selectable: bool) -> int:
    """Make every object of ``group`` selectable or not; deselects them when not. Returns how many were touched."""
    objects = group_objects(view_layer, group)
    for obj in objects:
        obj.hide_select = not selectable
        if not selectable:
            obj.select_set(False, view_layer=view_layer)
    return len(objects)


def toggle_target(state: str) -> bool:
    """What a click on a toggle in ``state`` sets: off only when everything is on (NONE and MIXED turn on)."""
    return state != ALL


def apply_preset(view_layer: Any, preset: KindPreset) -> None:
    """Write the preset's visibility and selectability to every group (a ``None`` list means all groups)."""
    for group in KIND_GROUPS:
        set_visible(view_layer, group, preset.visible is None or group.key in preset.visible)
        set_selectable(view_layer, group, preset.selectable is None or group.key in preset.selectable)
