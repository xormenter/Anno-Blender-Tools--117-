"""Drop keys a clip track can do without (constant or collinear runs), within a tolerance (14 §3.5)."""

from __future__ import annotations

import numpy as np

from .animation_clip import F64, AnimationClip


def _fits(times: F64, rot: F64, pos: F64, a: int, b: int, tolerance: float) -> bool:
    """True when every key strictly between ``a`` and ``b`` is reproduced by interpolating a and b."""
    span = times[b] - times[a]
    for i in range(a + 1, b):
        f = (times[i] - times[a]) / span if span > 0 else 0.0
        if float(np.max(np.abs(pos[a] + (pos[b] - pos[a]) * f - pos[i]))) > tolerance:
            return False
        q0, q1 = rot[a], rot[b] if float(np.dot(rot[a], rot[b])) >= 0 else -rot[b]
        q = q0 + (q1 - q0) * f
        q = q / max(float(np.linalg.norm(q)), 1e-12)
        if float(np.dot(q, rot[i])) < 0:
            q = -q
        if float(np.max(np.abs(q - rot[i]))) > tolerance:
            return False
    return True


def _kept(times: F64, rot: F64, pos: F64, tolerance: float) -> list[int]:
    n = len(times)
    if n <= 2:
        return list(range(n))
    kept = [0]
    anchor, end = 0, 2
    while end < n:
        if not _fits(times, rot, pos, anchor, end, tolerance):
            anchor = end - 1
            kept.append(anchor)
        end += 1
    kept.append(n - 1)
    return kept


def drop_redundant_keys(clip: AnimationClip, tolerance: float = 1e-4) -> AnimationClip:
    """A copy of ``clip`` without interior keys that linear interpolation of their neighbours reproduces."""
    tracks = []
    for joint, times, rotations, positions in clip.tracks:
        idx = _kept(times, rotations, positions, tolerance)
        tracks.append((joint, times[idx], rotations[idx], positions[idx]))
    return AnimationClip(clip.name, clip.duration, clip.frame_rate, tuple(tracks))
