"""The one Anno <-> Blender conversion (D1): Anno ``(x, y, z)`` -> Blender ``(x, z, y)``.

See ``README.md`` in this folder for the derivation.
"""

from __future__ import annotations

import math

import numpy as np
import numpy.typing as npt

from ..domain.transform import Quat, Transform, Vec3
from .quaternion import matrix_to_quat, quat_to_matrix

COORD_VERSION: int = 1
BASIS: npt.NDArray[np.float64] = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, 1.0, 0.0]], dtype=np.float64)
_BASIS4: npt.NDArray[np.float64] = np.eye(4, dtype=np.float64)
_BASIS4[:3, :3] = BASIS
_PERM: list[int] = [0, 2, 1]


def _anno_matrix(t: Transform) -> npt.NDArray[np.float64]:
    a = np.eye(4, dtype=np.float64)
    s = np.asarray(t.non_uniform_scale, dtype=np.float64) * float(t.scale)
    a[:3, :3] = quat_to_matrix(t.rotation) * s[np.newaxis, :]
    a[:3, 3] = t.position
    return a


def transform_to_blender_matrix(t: Transform) -> npt.NDArray[np.float64]:
    """Return the 4x4 Blender-space matrix ``M4 @ (T @ R @ S) @ M4^-1`` of an Anno transform."""
    return _BASIS4 @ _anno_matrix(t) @ _BASIS4


def _vec3(v: npt.NDArray[np.float64]) -> Vec3:
    return (float(v[0]), float(v[1]), float(v[2]))


def blender_matrix_to_transform(
    m: npt.NDArray[np.floating], previous: Transform | None = None, eps: float = 1e-5
) -> Transform:
    """Convert a Blender 4x4 matrix back to an Anno ``Transform``.

    Returns ``previous`` unchanged when it already produces ``m`` within ``eps`` (D3).
    Shear is not rejected; the best rotation is returned and the caller validates.
    """
    bm = np.asarray(m, dtype=np.float64)
    if previous is not None and np.max(np.abs(transform_to_blender_matrix(previous) - bm)) <= eps:
        return previous
    a = _BASIS4 @ bm @ _BASIS4
    lin = a[:3, :3]
    s = np.linalg.norm(lin, axis=0)
    if np.linalg.det(lin) < 0.0:
        s[0] = -s[0]
    safe = np.where(s == 0.0, 1.0, s)
    rs = lin / safe[np.newaxis, :]
    u, _, vt = np.linalg.svd(rs)
    r = u @ vt
    if np.linalg.det(r) < 0.0:
        u[:, -1] = -u[:, -1]
        r = u @ vt
    q = np.asarray(matrix_to_quat(r))
    if previous is not None and float(np.dot(q, previous.rotation)) < 0.0:
        q = -q
    if np.max(s) - np.min(s) <= eps:
        scale = float(s[0])
        nus: Vec3 = (1.0, 1.0, 1.0)
    else:
        scale = previous.scale if previous is not None else 1.0
        nus = _vec3(s / (scale if scale != 0.0 else 1.0))
    rot: Quat = (float(q[0]), float(q[1]), float(q[2]), float(q[3]))
    return Transform(position=_vec3(a[:3, 3]), rotation=rot, scale=scale, non_uniform_scale=nus)


def positions_to_blender(p: npt.NDArray[np.floating]) -> npt.NDArray[np.float32]:
    """Permute ``(N,3)`` Anno positions to Blender space (float32, ``-0.0`` preserved)."""
    return np.ascontiguousarray(np.asarray(p)[:, _PERM], dtype=np.float32)


def positions_to_anno(p: npt.NDArray[np.floating]) -> npt.NDArray[np.float32]:
    """Permute ``(N,3)`` Blender positions to Anno space (float32)."""
    return np.ascontiguousarray(np.asarray(p)[:, _PERM], dtype=np.float32)


def directions_to_blender(d: npt.NDArray[np.floating]) -> npt.NDArray[np.float32]:
    """Convert ``(N,3)`` direction vectors (normals, tangents) to Blender space."""
    return positions_to_blender(d)


def directions_to_anno(d: npt.NDArray[np.floating]) -> npt.NDArray[np.float32]:
    """Convert ``(N,3)`` direction vectors (normals, tangents) to Anno space."""
    return positions_to_anno(d)


def flip_winding(corner_vertex: npt.NDArray[np.integer]) -> npt.NDArray[np.integer]:
    """Swap corners 1 and 2 of every triangle; accepts flat ``(3T,)`` or ``(T,3)`` arrays."""
    a = np.asarray(corner_vertex)
    tri = a.reshape(-1, 3)[:, [0, 2, 1]]
    return np.ascontiguousarray(tri.reshape(a.shape))


def rotation_to_blender(q: Quat) -> Quat:
    """``R_b = M R_a M^-1`` as a quaternion: ``(-x, -z, -y, w)`` (M is a reflection)."""
    x, y, z, w = q
    return (-x, -z, -y, w)


def rotation_to_anno(q: Quat) -> Quat:
    """Inverse of ``rotation_to_blender`` (the same mapping, M is an involution)."""
    x, y, z, w = q
    return (-x, -z, -y, w)


def euler_y_degrees_to_blender_z(yaw_deg: float) -> float:
    """Anno dummy ``RotationY`` (degrees, about Anno +Y) -> Blender Z rotation in radians.

    Since ``M R_y(t) M^-1 = R_z(-t)``, the sign flips: ``rz = -radians(yaw)``.
    """
    return -math.radians(yaw_deg)


def blender_z_to_euler_y_degrees(rz: float) -> float:
    """Inverse of ``euler_y_degrees_to_blender_z``."""
    return -math.degrees(rz)
