"""Everything the simulation looks up from the outside world, injected as callables."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from .clip_info import ClipInfo
from .dummy_pose import DummyPose
from .segment import Vec3


@dataclass(frozen=True, slots=True)
class SimWorld:
    """``clip_info(unit_cfg, sequence_id)``, ``pick_unit(guids, rng) -> (guid, unit_cfg)``, ``spline_points(name)``
    (approximation points, () unknown), ``rotation_speed(guid) -> (RotationSpeed, SpotTurn)`` in deg/s."""

    dummies: Mapping[str, DummyPose]
    clip_info: Callable[[str, int], ClipInfo | None]
    pick_unit: Callable[[tuple[tuple[int, int], ...], random.Random], tuple[int, str]]
    spline_points: Callable[[str], tuple[Vec3, ...]]
    rotation_speed: Callable[[int], tuple[float, float]]
