"""Keeps the Empty ``ANNO_ParticleView`` on the 3D viewport's eye, so particle sprites face the view.

Geometry Nodes cannot read the viewport, only the scene camera; ``ANNO_RDP_Playback`` therefore faces this Empty
while drawing the viewport and the active camera in renders. A timer copies the view of the largest 3D viewport
and writes only on change, so an idle view costs no re-evaluation. The Empty must sit in the scene, or the
depsgraph never evaluates it and Object Info reads the origin; it is tiny, unselectable, not rendered and under no
asset root, so it is never exported.
"""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ..timer_registry import add_timer, cancel_timers

log = logging.getLogger(__name__)

VIEW_NAME = "ANNO_ParticleView"
GROUP_NAME = "ANNO_RDP_Playback"
INTERVAL = 0.05  # seconds between view checks
_EPSILON = 1e-5


def view_object() -> bpy.types.Object:
    """The view Empty, created on first use."""
    obj = bpy.data.objects.get(VIEW_NAME)
    if obj is None or obj.type != "EMPTY":
        obj = bpy.data.objects.new(VIEW_NAME, None)
        obj.empty_display_size = 0.01
        obj.hide_select = True
        obj.hide_render = True
    _link(obj)
    return obj


def _link(obj: bpy.types.Object) -> None:
    scene = bpy.context.scene
    if scene is not None and scene.collection.objects.get(obj.name) is None:
        scene.collection.objects.link(obj)


def _view_areas() -> list[Any]:
    window_manager = bpy.context.window_manager
    windows = window_manager.windows if window_manager else ()
    return [area for window in windows for area in window.screen.areas if area.type == "VIEW_3D"]


def _largest_view(areas: list[Any]) -> Any:
    largest = max(areas, key=lambda area: area.width * area.height, default=None)
    return None if largest is None else largest.spaces.active.region_3d


def follow_view() -> bool:
    """Move the view Empty onto the eye of the largest 3D viewport; True when it moved."""
    group = bpy.data.node_groups.get(GROUP_NAME)
    if group is None:
        return False  # no particle previews in this file
    areas = _view_areas()
    region = _largest_view(areas)
    obj = bpy.data.objects.get(VIEW_NAME)
    if region is None or obj is None:
        return False
    _link(obj)  # another scene may be active now
    eye = region.view_matrix.inverted()
    if all(
        abs(a - b) < _EPSILON
        for row, old in zip(eye, obj.matrix_world, strict=True)
        for a, b in zip(row, old, strict=True)
    ):
        return False
    obj.matrix_world = eye
    for area in areas:  # a timer's change is evaluated but not drawn until something else redraws the view
        area.tag_redraw()
    return True


def _tick() -> float:
    try:
        follow_view()
    except Exception:  # never let the timer die: a later redraw may succeed
        log.debug("particle view follow failed", exc_info=True)
    return INTERVAL


def register_extra() -> None:
    if not bpy.app.background:
        add_timer(__name__, _tick, INTERVAL, persistent=True)


def unregister_extra() -> None:
    cancel_timers(__name__)
