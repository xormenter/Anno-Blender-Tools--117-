"""Animation clips read from an anim rdm, in Blender space (14 §3.3)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

F64 = npt.NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class AnimationClip:
    """One clip. Per track: (joint name, key times s [n], rotations [n, 4] (x, y, z, w), positions [n, 3]).

    Rotations and positions are the joint's local transform relative to its parent, already un-conjugated and
    converted to Blender axes exactly like the skeleton's bind pose (``rdm_mesh_reader._decode_skeleton``), so
    ``world = parent_world @ T(position) R(rotation)`` holds in Blender space as it does in the toolbox ``CRig``.
    """

    name: str
    duration: float  # seconds
    frame_rate: int
    tracks: tuple[tuple[str, F64, F64, F64], ...]

    @property
    def joints(self) -> frozenset[str]:
        return frozenset(name for name, times, _r, _p in self.tracks if len(times))
