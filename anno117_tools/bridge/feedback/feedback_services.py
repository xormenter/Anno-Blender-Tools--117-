"""Services of the feedback preview: unit resolving, clip info and the simulation run.

Everything is stateless; caches live in ``bpy.app.driver_namespace`` (Blender's per-session dictionary).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

import bpy

from ...core.domain.data_path import DataPath
from ...core.feedback.clip_info import ClipInfo
from ...core.feedback.feedback_sim import FeedbackSim
from ...core.feedback.segment import Vec3
from ...core.feedback.sim_result import SimResult
from ...core.feedback.sim_world import SimWorld
from ...core.feedback.unit_sequences import UnitSequences
from ...core.game_data.asset_index import AssetIndex
from ...core.game_data.asset_record import DEFAULT_ROTATION_SPEED, AssetRecord
from ...core.game_data.modops_overlay import ModOpsOverlay
from ...core.game_data.unit_resolver import UnitResolver
from ...core.geometry.rdm_mesh_reader import read_rdm_animations_cached
from ...core.vfs.path_resolver import model_path_candidates
from ..services.project_service import ProjectService
from .feedback_model import read_configs, read_dummies, read_splines
from .feedback_nodes import find_feedback_group

if TYPE_CHECKING:
    from bpy.types import Context, Object

    from ...core.vfs.file_source import FileSource

log = logging.getLogger(__name__)

OVERLAY_KEY = "anno117_feedback_overlay"
UNIT_CFG_KEY = "anno117_feedback_unit_cfgs"
CLIP_KEY = "anno117_feedback_clips"
RESULT_KEY = "anno117_feedback_results"

_Resolve = Callable[[int], AssetRecord | None]


def _cache(key: str) -> dict[Any, Any]:
    namespace = bpy.app.driver_namespace
    cache = namespace.get(key)
    if not isinstance(cache, dict):
        cache = {}
        namespace[key] = cache
    return cache


def _overlay(mod_root: Path | None, index: AssetIndex, check: bool) -> ModOpsOverlay | None:
    """The cached overlay of ``mod_root``, re-read when ``check`` finds the patch files changed."""
    if mod_root is None or not mod_root.is_dir():
        return None
    cache = _cache(OVERLAY_KEY)
    cached = cache.get("overlay")
    if (
        isinstance(cached, ModOpsOverlay)
        and cache.get("root") == str(mod_root)
        and not (check and not cached.is_current(mod_root))
    ):
        return cached
    overlay = ModOpsOverlay.read(mod_root, index.resolve)
    cache["overlay"] = overlay
    cache["root"] = str(mod_root)
    return overlay


def _record_resolver(project: ProjectService, check: bool) -> _Resolve | None:
    index = project.asset_index()
    if index is None:
        return None
    overlay = _overlay(project.mod_root, index, check)
    records = None if overlay is None else overlay.records()
    return lambda guid: index.resolve(guid, records)


def unit_resolver(context: Context) -> UnitResolver | None:
    """A resolver over the asset index plus the mod folder's ModOps patches; None without a game asset index."""
    try:
        resolve = _record_resolver(ProjectService(context), True)
        return None if resolve is None else UnitResolver(resolve)
    except Exception:
        log.exception("unit resolver failed")
        return None


def _unit_sequences(fs: FileSource, unit_cfg: str) -> UnitSequences | None:
    cache = _cache(UNIT_CFG_KEY)
    if unit_cfg in cache:
        found: UnitSequences | None = cache[unit_cfg]
        return found
    parsed: UnitSequences | None = None
    try:
        parsed = UnitSequences.parse(fs.read(DataPath.of(unit_cfg)), unit_cfg)
    except Exception:
        log.exception("unit cfg %s cannot be read", unit_cfg)
    cache[unit_cfg] = parsed
    return parsed


def _root_distance(clip: Any) -> float:
    """Net horizontal (Blender XY) travel of the first animated joint, the root, over the clip."""
    for _name, times, _rotations, positions in clip.tracks:
        if len(times) >= 2 and len(positions) >= 2:
            return float(math.hypot(positions[-1][0] - positions[0][0], positions[-1][1] - positions[0][1]))
    return 0.0


def _clip_measure(fs: FileSource, clip_path: str) -> tuple[float, float] | None:
    """``(duration s, root distance)`` of an animation rdm, cached per path."""
    cache = _cache(CLIP_KEY)
    if clip_path in cache:
        found: tuple[float, float] | None = cache[clip_path]
        return found
    measured: tuple[float, float] | None = None
    try:
        path = next((p for p in model_path_candidates(clip_path) if fs.exists(p)), None)
        if path is None:
            log.warning("animation not found: %s", clip_path)
        else:
            decoded = read_rdm_animations_cached(fs.read(path))
            if decoded:
                measured = (float(decoded[0].duration), _root_distance(decoded[0]))
    except Exception:
        log.exception("animation %s cannot be measured", clip_path)
    cache[clip_path] = measured
    return measured


def clip_info(fs: FileSource, unit_cfg: str, sequence_id: int) -> ClipInfo | None:
    """Length and root speed of the primary clip of ``sequence_id`` of ``unit_cfg``; None when either is unknown.

    ``root_speed`` = net horizontal root-joint travel over the clip / (clip length / sequence Speed).
    """
    sequences = _unit_sequences(fs, unit_cfg)
    sequence = None if sequences is None else sequences.get(sequence_id)
    if sequence is None:
        return None
    primary = sequence.primary
    if primary is None:
        return ClipInfo("", 0.0)
    clip_path, speed, looped = primary
    measured = _clip_measure(fs, clip_path)
    if measured is None:
        return ClipInfo(clip_path, 0.0, 0.0, looped)
    duration, distance = measured
    length = duration / speed if speed > 0.0 else duration
    return ClipInfo(clip_path, length, distance / length if length > 0.0 else 0.0, looped)


def _results() -> dict[str, SimResult]:
    return _cache(RESULT_KEY)


def simulate(
    context: Context,
    root: Object,
    seed: int,
    loop_choice: Mapping[int, int] | None,
    window: float | None,
    roll_create_chance: bool,
) -> SimResult | None:
    """Run the simulation of the feedback group of ``root`` and cache the result under ``root.name``. Never raises."""
    try:
        group = find_feedback_group(root)
        if group is None:
            return None
        project = ProjectService(context)
        resolve = _record_resolver(project, True)
        resolver = UnitResolver(resolve or (lambda _guid: None))
        fs = project.file_system()
        splines: Mapping[str, tuple[Vec3, ...]] = read_splines(group)

        def speeds(guid: int) -> tuple[float, float]:
            record = None if resolve is None else resolve(guid)
            rotation = record.rotation_speed if record is not None else None
            spot = record.spot_turn_speed if record is not None else None
            return (
                DEFAULT_ROTATION_SPEED if rotation is None else rotation,
                DEFAULT_ROTATION_SPEED if spot is None else spot,
            )

        world = SimWorld(
            dummies=read_dummies(group),
            clip_info=lambda cfg, sequence: clip_info(fs, cfg, sequence) if cfg else None,
            pick_unit=resolver.pick,
            spline_points=lambda name: splines.get(name, ()),
            rotation_speed=speeds,
        )
        result = FeedbackSim.run(read_configs(group), world, seed, loop_choice, window, roll_create_chance)
        _results()[root.name] = result
        return result
    except Exception:
        log.exception("feedback simulation of %s failed", getattr(root, "name", "?"))
        return None


def cached_result(root: Object) -> SimResult | None:
    """The last simulation result of ``root``, None when none was run."""
    return _results().get(root.name)


def clear_cache(root: Object | None = None) -> None:
    """Drop the result of ``root``, or every result (not the clip / unit caches) when None."""
    if root is None:
        _results().clear()
    else:
        _results().pop(root.name, None)


def unit_sequences(context: Context, unit_cfg: str) -> UnitSequences | None:
    """The sequences of ``unit_cfg`` (cached), read through the project's layered file system."""
    try:
        return _unit_sequences(ProjectService(context).file_system(), unit_cfg)
    except Exception:
        log.exception("unit sequences of %s failed", unit_cfg)
        return None


def mod_records(context: Context) -> Mapping[int, AssetRecord]:
    """The asset records the mod folder's ModOps patches add or change (empty without a mod folder)."""
    try:
        project = ProjectService(context)
        index = project.asset_index()
        overlay = None if index is None else _overlay(project.mod_root, index, False)
        return {} if overlay is None else overlay.records()
    except Exception:
        log.exception("mod records failed")
        return {}
