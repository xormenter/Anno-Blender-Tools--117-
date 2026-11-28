"""Placement of a part in Anno space, exactly as an ORIENTATION_TRANSFORM stores it."""

from __future__ import annotations

from dataclasses import dataclass

Vec3 = tuple[float, float, float]
Quat = tuple[float, float, float, float]  # x, y, z, w (file order)


@dataclass(frozen=True, slots=True)
class Transform:
    position: Vec3 = (0.0, 0.0, 0.0)
    rotation: Quat = (0.0, 0.0, 0.0, 1.0)
    scale: float = 1.0
    non_uniform_scale: Vec3 = (1.0, 1.0, 1.0)
