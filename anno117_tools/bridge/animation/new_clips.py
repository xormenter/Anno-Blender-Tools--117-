"""New Anno animations: an ANIMATION sub-element that remembers a Blender Action, sampled on export (14 §3.5).

The link is the custom property ``anno_action`` (the Action's name) on the ANIMATION sub-element. Only sub-elements
carrying it are written on export; imported clips without it are never rewritten (the original rdm stays).
"""

from __future__ import annotations

import logging
import re
from typing import Any

import bpy

from ...core.domain.data_path import DataPath
from ...core.domain.uid import new_uid
from ...core.geometry.animation_writer import write_rdm_animation
from ...core.geometry.key_reducer import drop_redundant_keys
from ...core.schema.field_spec import FieldKind
from .. import kinds
from ..properties.field_access import get_scalar, set_scalar
from .action_sampler import DEFAULT_CLIP_RATE, sample_action
from .animation_loader import scene_fps
from .sequence_rows import ANIMATION, ANIMATIONS_LIST

log = logging.getLogger(__name__)

ACTION_LINK = "anno_action"
_TOKEN = re.compile(r"[^A-Za-z0-9_.-]+")
REDUNDANT_KEY_TOLERANCE = 1e-4


def sanitize(text: str) -> str:
    return _TOKEN.sub("_", text).strip("_.") or "clip"


def _root(obj: Any) -> Any:
    node = obj
    while node.parent is not None and node.anno.kind != kinds.ASSET:
        node = node.parent
    return node


def new_clip_path(model: Any, action: Any) -> str:
    """``<asset folder>/anim/<model>_<action>.rdm`` (``anim/...`` for an asset without a path)."""
    root = _root(model)
    path = str(root.anno.asset.data_path) if root.anno.kind == kinds.ASSET else ""
    folder = DataPath.of(path).parent.text if path else ""
    name = f"anim/{sanitize(model.name)}_{sanitize(str(action.name))}.rdm"
    return f"{folder}/{name}" if folder else name


def linked_sub(model: Any, action: Any) -> Any:
    return next(
        (s for s in model.anno.element.sub_elements if s.spec == ANIMATION and s.get(ACTION_LINK) == action.name),
        None,
    )


def add_animation(model: Any, action: Any) -> Any:
    """Append (or return the existing) ANIMATION sub-element for ``action`` on the armature ``model``."""
    existing = linked_sub(model, action)
    if existing is not None:
        return existing
    data = model.anno.element
    template = next((s for s in data.sub_elements if s.spec == ANIMATION and s.list_key == ANIMATIONS_LIST), None)
    sub = data.sub_elements.add()
    sub.spec = ANIMATION
    sub.uid = new_uid()
    sub.list_key = ANIMATIONS_LIST
    sub.parent = -1
    sub.order = str(template.order) if template is not None else ""
    set_scalar(sub.fields, "ConfigType", FieldKind.STRING, ANIMATION)
    set_scalar(sub.fields, "FileName", FieldKind.STRING, new_clip_path(model, action))
    set_scalar(sub.fields, "PresetName", FieldKind.STRING, "")
    set_scalar(sub.fields, "LoopCount", FieldKind.INT, 0)
    set_scalar(sub.fields, "Scale", FieldKind.STRING, "1")
    sub[ACTION_LINK] = str(action.name)
    order = [k for k in str(data.order).split("|") if k]
    if order and ANIMATIONS_LIST not in order:
        data.order = "|".join([*order, ANIMATIONS_LIST])
    return sub


def clip_files(model: Any, scene: Any, rate: int = DEFAULT_CLIP_RATE) -> list[tuple[DataPath, bytes]]:
    """(path, rdm bytes) of every ANIMATION of ``model`` linked to an Action. Raises when one cannot be built."""
    out = []
    fps = scene_fps(scene)
    for sub in model.anno.element.sub_elements:
        if sub.spec != ANIMATION or not sub.get(ACTION_LINK):
            continue
        action = bpy.data.actions.get(str(sub[ACTION_LINK]))
        file = str(get_scalar(sub.fields, "FileName", "") or "")
        if action is None:
            raise ValueError(f"{model.name}: Action {sub[ACTION_LINK]!r} of animation {file!r} no longer exists")
        if not file:
            raise ValueError(f"{model.name}: animation of Action {action.name!r} has no FileName")
        path = DataPath.of(file)
        if path.suffix != ".rdm":
            path = path.with_suffix(".rdm")
        clip = drop_redundant_keys(sample_action(action, model, fps, path.stem, rate), REDUNDANT_KEY_TOLERANCE)
        out.append((path, write_rdm_animation(clip)))
    return out
