"""A dummy as the simulation sees it."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DummyPose:
    """Position in file space (x, y, z, y up), ``rotation_y`` in radians, ``group`` the owning dummy group name."""

    name: str
    group: str
    position: tuple[float, float, float]
    rotation_y: float
