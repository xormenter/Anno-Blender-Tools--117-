"""Load a model's ANIMATION clips as Actions when needed (14 §3.3).

An Action is cached in ``bpy.data`` by its key (file | rig signature | fps), so models sharing an anim rdm and a rig
share one Action, and a change of the scene rate builds a new one. The addon never changes the scene rate.
"""

from __future__ import annotations

import logging
from pathlib import PurePosixPath
from typing import Any

import bpy

from ...core.geometry.rdm_mesh_reader import read_rdm_animations_cached
from ...core.vfs.path_resolver import model_path_candidates
from .action_builder import build_action, rig_signature
from .sequence_rows import model_clips

log = logging.getLogger(__name__)

KEY = "anno_key"
DURATION = "anno_duration"
FPS = "anno_fps"
FILE = "anno_file"
MISSING = "anno_missing_joints"


def scene_fps(scene: Any) -> float:
    return float(scene.render.fps) / float(scene.render.fps_base or 1.0)


def action_key(file: str, armature: Any, fps: float) -> str:
    return f"{file.lower()}|{rig_signature(armature)}|{fps:.3f}"


def cached_action(file: str, armature: Any, fps: float) -> Any:
    key = action_key(file, armature, fps)
    return next((a for a in bpy.data.actions if a.get(KEY) == key), None)


def clip_action(model: Any, position: int, fps: float) -> Any:
    """The loaded Action of clip ``position`` of ``model`` at ``fps``, None when not loaded (or no armature)."""
    clips = model_clips(model)
    if model.type != "ARMATURE" or not 0 <= position < len(clips):
        return None
    return cached_action(clips[position][0], model, fps)


def read_clip(file: str, fs: Any) -> Any:
    """The decoded animation of the rdm ``file``. Raises on a missing or empty file."""
    path = next((p for p in model_path_candidates(file) if fs.exists(p)), None)
    if path is None:
        raise FileNotFoundError(f"animation not found: {file}")
    decoded = read_rdm_animations_cached(fs.read(path))
    if not decoded:
        raise ValueError(f"{file} holds no animation")
    return decoded[0]


def load_clip(model: Any, position: int, fs: Any, fps: float) -> Any:
    """The Action of clip ``position`` of the armature ``model`` (built on first use). Raises on a missing file."""
    clips = model_clips(model)
    if model.type != "ARMATURE":
        raise ValueError(f"{model.name} has no skeleton")
    if not 0 <= position < len(clips):
        raise IndexError(f"{model.name} has no animation {position}")
    file = clips[position][0]
    found = cached_action(file, model, fps)
    if found is not None:
        return found
    clip = read_clip(file, fs)
    action, _keyed = build_action(clip, model, fps, f"anno:{PurePosixPath(file).stem}")
    action[KEY] = action_key(file, model, fps)
    action[FILE] = file
    action[FPS] = fps
    action[DURATION] = clip.duration
    bones = {b.name for b in model.data.bones}
    action[MISSING] = len(clip.joints - bones)
    log.info(
        "animation %s: %d tracks, %.2f s, %d joints not in %s",
        file,
        len(clip.tracks),
        clip.duration,
        int(action[MISSING]),
        model.name,
    )
    return action
