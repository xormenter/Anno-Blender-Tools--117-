"""Skeleton data read from an rdm, in Blender space."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Joint:
    """One joint: name bytes, parent (-1 root), stored inverse-bind position, un-conjugated rotation (x, y, z, w)."""

    name: bytes
    parent: int
    bind_position: tuple[float, float, float]
    bind_rotation: tuple[float, float, float, float]


@dataclass(frozen=True, slots=True)
class Skeleton:
    """An ordered tuple of joints (parents first as stored)."""

    joints: tuple[Joint, ...]
