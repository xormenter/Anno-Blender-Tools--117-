"""AnimationClip -> anim rdm bytes: the exact inverse of ``rdm_mesh_reader.read_rdm_animations`` (14 §3.5)."""

from __future__ import annotations

import numpy as np

from ...vendor.annotoolbox_formats.rdmread import SAnimation, SKeyframe, STrack
from ...vendor.annotoolbox_formats.rdmwrite import write_animation_rdm
from .animation_clip import AnimationClip
from .coordinate_system import positions_to_anno


def write_rdm_animation(clip: AnimationClip, source: str = "") -> bytes:
    """Encode ``clip`` (Blender space) as an animation rdm. Rotations are stored conjugated (x, z, y, w)."""
    tracks = []
    for joint, times, rotations, positions in clip.tracks:
        stored = np.asarray(rotations, dtype=np.float64).reshape(-1, 4)[:, [0, 2, 1, 3]]
        anno = positions_to_anno(np.asarray(positions, dtype=np.float64).reshape(-1, 3))
        keys = [
            SKeyframe(
                (float(r[0]), float(r[1]), float(r[2]), float(r[3])),
                (float(p[0]), float(p[1]), float(p[2])),
                float(t),
            )
            for t, r, p in zip(times, stored, anno, strict=True)
        ]
        tracks.append(STrack(joint, keys))
    animation = SAnimation(clip.name, round(clip.duration * 1000.0), int(clip.frame_rate), tracks)
    return write_animation_rdm([animation], source=source)
