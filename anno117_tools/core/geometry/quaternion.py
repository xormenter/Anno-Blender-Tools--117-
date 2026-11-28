"""Small numpy quaternion helpers. Quaternions are ``(x, y, z, w)`` (file order)."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import numpy.typing as npt

from ..domain.transform import Quat

QuatLike = Sequence[float] | npt.NDArray[np.floating]


def _as_quat(q: QuatLike) -> Quat:
    a = np.asarray(q, dtype=np.float64).reshape(4)
    return (float(a[0]), float(a[1]), float(a[2]), float(a[3]))


def quat_to_matrix(q: QuatLike) -> npt.NDArray[np.float64]:
    """Return the 3x3 rotation matrix of ``q`` (normalised first; zero quat -> identity)."""
    a = np.asarray(q, dtype=np.float64).reshape(4)
    n = float(np.linalg.norm(a))
    if n == 0.0:
        return np.eye(3, dtype=np.float64)
    x, y, z, w = a / n
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ],
        dtype=np.float64,
    )


def matrix_to_quat(m: npt.NDArray[np.floating]) -> Quat:
    """Convert a proper 3x3 rotation matrix to a unit quaternion with ``w >= 0``."""
    r = np.asarray(m, dtype=np.float64)[:3, :3]
    tr = float(r[0, 0] + r[1, 1] + r[2, 2])
    if tr > 0.0:
        s = np.sqrt(tr + 1.0) * 2.0
        q = np.array([(r[2, 1] - r[1, 2]) / s, (r[0, 2] - r[2, 0]) / s, (r[1, 0] - r[0, 1]) / s, 0.25 * s])
    elif r[0, 0] > r[1, 1] and r[0, 0] > r[2, 2]:
        s = np.sqrt(1.0 + r[0, 0] - r[1, 1] - r[2, 2]) * 2.0
        q = np.array([0.25 * s, (r[0, 1] + r[1, 0]) / s, (r[0, 2] + r[2, 0]) / s, (r[2, 1] - r[1, 2]) / s])
    elif r[1, 1] > r[2, 2]:
        s = np.sqrt(1.0 + r[1, 1] - r[0, 0] - r[2, 2]) * 2.0
        q = np.array([(r[0, 1] + r[1, 0]) / s, 0.25 * s, (r[1, 2] + r[2, 1]) / s, (r[0, 2] - r[2, 0]) / s])
    else:
        s = np.sqrt(1.0 + r[2, 2] - r[0, 0] - r[1, 1]) * 2.0
        q = np.array([(r[0, 2] + r[2, 0]) / s, (r[1, 2] + r[2, 1]) / s, 0.25 * s, (r[1, 0] - r[0, 1]) / s])
    q = q / np.linalg.norm(q)
    if q[3] < 0.0:
        q = -q
    return _as_quat(q)


def quat_multiply(a: QuatLike, b: QuatLike) -> Quat:
    """Hamilton product ``a * b`` (apply ``b`` first, then ``a``)."""
    ax, ay, az, aw = _as_quat(a)
    bx, by, bz, bw = _as_quat(b)
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def quat_conjugate(q: QuatLike) -> Quat:
    """Return the conjugate ``(-x, -y, -z, w)``."""
    x, y, z, w = _as_quat(q)
    return (-x, -y, -z, w)


def quat_equal(a: QuatLike, b: QuatLike, eps: float = 1e-6) -> bool:
    """True when ``a`` and ``b`` describe the same rotation (``q`` and ``-q`` are equal)."""
    qa = np.asarray(a, dtype=np.float64).reshape(4)
    qb = np.asarray(b, dtype=np.float64).reshape(4)
    return bool(np.max(np.abs(qa - qb)) <= eps or np.max(np.abs(qa + qb)) <= eps)
