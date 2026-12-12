"""Services of the feedback preview: unit resolving, clip info and the simulation run.

Everything is stateless; caches live in ``SessionState``.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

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
from ..error_log import report_error
from ..services.project_service import ProjectService
from ..session_state import get_session
from .feedback_model import read_configs, read_dummies, read_splines
from .feedback_nodes import find_feedback_group
from .object_uid import ensure_uid, get_uid

if TYPE_CHECKING:
    from bpy.types import Context, Object

    from ...core.vfs.file_source import FileSource

log = logging.getLogger(__name__)

_Resolve = Callable[[int], AssetRecord | None]
_NO_RECORDS: Mapping[int, AssetRecord] = MappingProxyType({})


def _overlay(mod_root: Path | None, index: AssetIndex, check: bool, recheck_after: float = 0.0) -> ModOpsOverlay | None:
    """The cached overlay of ``mod_root``, re-read when ``check`` finds the patch files changed.

    A check re-reads every patch file of the mod folder; ``recheck_after`` skips it when the last check is younger
    than that many seconds (panel redraws run every frame during playback).
    """
    if mod_root is None or not mod_root.is_dir():
        return None
    cache = get_session().feedback_overlay
    cached = cache.get("overlay")
    if isinstance(cached, ModOpsOverlay) and cache.get("root") == str(mod_root):
        if not check:
            return cached
        now = time.monotonic()
        if recheck_after > 0.0 and now - float(cache.get("checked", -math.inf)) < recheck_after:
            return cached
        current = cached.is_current(mod_root)
        cache["checked"] = time.monotonic()
        if current:
            return cached
    overlay = ModOpsOverlay.read(mod_root, index.resolve)
    cache["overlay"] = overlay
    cache["root"] = str(mod_root)
    cache["checked"] = time.monotonic()
    return overlay


def _record_resolver(project: ProjectService, check: bool, recheck_after: float = 0.0) -> _Resolve | None:
    index = project.asset_index()
    if index is None:
        return None
    overlay = _overlay(project.mod_root, index, check, recheck_after)
    records = None if overlay is None else overlay.records()
    return lambda guid: index.resolve(guid, records)


def unit_resolver(context: Context, recheck_after: float = 0.0) -> UnitResolver | None:
    """A resolver over the asset index plus the mod folder's ModOps patches; None without a game asset index.

    ``recheck_after``: see ``_overlay`` (UI drawing passes a second; actions that build from it pass nothing).
    """
    try:
        resolve = _record_resolver(ProjectService(context), True, recheck_after)
        return None if resolve is None else UnitResolver(resolve)
    except Exception:
        report_error("unit resolver failed", logger=log)
        return None


def _unit_sequences(fs: FileSource, unit_cfg: str) -> UnitSequences | None:
    cache = get_session().feedback_unit_cfgs
    if unit_cfg in cache:
        found: UnitSequences | None = cache[unit_cfg]
        return found
    parsed: UnitSequences | None = None
    try:
        parsed = UnitSequences.parse(fs.read(DataPath.of(unit_cfg)), unit_cfg)
    except Exception:
        report_error(f"unit cfg {unit_cfg} cannot be read", logger=log)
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
    cache = get_session().feedback_clips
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
        report_error(f"animation {clip_path} cannot be measured", logger=log)
    cache[clip_path] = measured
    return measured


def clip_info(fs: FileSource, unit_cfg: str, sequence_id: int, fallback: bool = True) -> ClipInfo | None:
    """Length and root speed of the primary clip of ``sequence_id`` of ``unit_cfg``; None when either is unknown.

    ``root_speed`` = net horizontal root-joint travel over the clip / (clip length / sequence Speed).
    """
    sequences = _unit_sequences(fs, unit_cfg)
    sequence = None if sequences is None else sequences.resolve(sequence_id, fallback)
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
    return get_session().feedback_results


def simulate(
    context: Context,
    root: Object,
    seed: int,
    loop_choice: Mapping[int, int] | None,
    window: float | None,
    roll_create_chance: bool,
    sequence_fallback: bool = True,
) -> SimResult | None:
    """Run the simulation of the feedback group of ``root`` and cache the result under the root's uid. Never raises."""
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
            clip_info=lambda cfg, sequence: clip_info(fs, cfg, sequence, sequence_fallback) if cfg else None,
            pick_unit=resolver.pick,
            spline_points=lambda name: splines.get(name, ()),
            rotation_speed=speeds,
        )
        result = FeedbackSim.run(read_configs(group), world, seed, loop_choice, window, roll_create_chance)
        _results()[ensure_uid(root)] = result
        return result
    except Exception:
        report_error(f"feedback simulation of {getattr(root, 'name', '?')} failed", logger=log)
        return None


def cached_result(root: Object) -> SimResult | None:
    """The last simulation result of ``root``, None when none was run."""
    return _results().get(get_uid(root))


def clear_cache(root: Object | None = None) -> None:
    """Drop the result of ``root``, or every result (not the clip / unit caches) when None."""
    if root is None:
        _results().clear()
    else:
        _results().pop(get_uid(root), None)


def unit_sequences(context: Context, unit_cfg: str) -> UnitSequences | None:
    """The sequences of ``unit_cfg`` (cached), read through the project's layered file system."""
    try:
        return _unit_sequences(ProjectService(context).file_system(), unit_cfg)
    except Exception:
        report_error(f"unit sequences of {unit_cfg} failed", logger=log)
        return None


def mod_records(context: Context, index: AssetIndex) -> Mapping[int, AssetRecord]:
    """The asset records the mod folder's ModOps patches add or change (empty without a mod folder).

    ``index`` is the already loaded asset index: loading one here is too slow for UI callbacks. The same object
    is returned until the patches are re-read.
    """
    try:
        overlay = _overlay(ProjectService(context).mod_root, index, False)
        return _NO_RECORDS if overlay is None else overlay.records()
    except Exception:
        report_error("mod records failed", logger=log)
        return _NO_RECORDS
