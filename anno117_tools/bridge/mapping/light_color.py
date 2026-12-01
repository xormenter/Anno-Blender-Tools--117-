"""Preview colour of LIGHT objects, derived from the cfg fields (Diffuse, else ColorGraph) and the scene preview mode.

The element data is the source of truth; ``light.color`` is display only and is never read back on export.
"""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...core.domain.color_graph import Rgba, sample_color_graph
from .. import kinds
from ..properties.field_access import get_scalar, get_vector

log = logging.getLogger(__name__)

MODE_DEFAULT = "DEFAULT"
MODE_TIME = "TIME"
_KEY_SPEC = "LIGHT_ColorKey"


def _rgba(values: tuple[float | None, ...] | None) -> Rgba | None:
    if values is None:
        return None
    padded = [1.0 if v is None else float(v) for v in values[:4]]
    padded += [1.0] * (4 - len(padded))
    return (padded[0], padded[1], padded[2], padded[3])


def graph_keys(data: Any) -> list[tuple[float, Rgba]]:
    """The ColorGraph keys of an AnnoElementData as ``(t, rgba)``."""
    keys: list[tuple[float, Rgba]] = []
    for sub in data.sub_elements:
        if sub.spec != _KEY_SPEC or int(sub.parent) != -1:
            continue
        colour = _rgba(get_vector(sub.fields, "c"))
        if colour is not None:
            keys.append((float(get_scalar(sub.fields, "t", 0.0) or 0.0), colour))
    return keys


def light_rgb(data: Any, mode: str, t: float) -> tuple[float, float, float]:
    """TIME mode: the ColorGraph at ``t`` when it has keys.

    Otherwise Diffuse, else the lowest ColorGraph key, else white.

    Diffuse is a required field of every LIGHT, so in TIME mode it must not win over the graph.
    """
    keys = graph_keys(data)
    if mode == MODE_TIME and keys:
        colour = sample_color_graph(keys, t)
    else:
        colour = _rgba(get_vector(data.fields, "Diffuse"))
        if colour is None:
            colour = sample_color_graph(keys, None)
    if colour is None:
        return (1.0, 1.0, 1.0)
    return (colour[0], colour[1], colour[2])


def refresh_light(obj: Any, scene: Any | None = None) -> None:
    """Recompute ``obj.data.color`` from its element data; no-op for anything but a LIGHT object."""
    if obj is None or obj.type != "LIGHT" or obj.data is None or obj.anno.kind != kinds.LIGHT:
        return
    scene = scene or bpy.context.scene
    project = scene.anno_project
    obj.data.color = light_rgb(obj.anno.element, str(project.light_preview_mode), float(project.light_preview_t))


def refresh_all_lights(scene: Any) -> None:
    """Refresh every LIGHT object in the file; one failing light is logged and skipped."""
    for obj in bpy.data.objects:
        try:
            refresh_light(obj, scene)
        except Exception:
            log.exception("light colour refresh failed for %s", obj.name)
