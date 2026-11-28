from __future__ import annotations

import math

import numpy as np
from hypothesis import given
from hypothesis import strategies as st

from anno117_tools.core.geometry.quaternion import (
    matrix_to_quat,
    quat_conjugate,
    quat_equal,
    quat_multiply,
    quat_to_matrix,
)

H = math.sqrt(0.5)


def test_identity() -> None:
    assert np.allclose(quat_to_matrix((0, 0, 0, 1)), np.eye(3))
    assert np.allclose(quat_to_matrix((0, 0, 0, 0)), np.eye(3))


def test_known_90_deg_about_z() -> None:
    expected = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]], dtype=float)
    assert np.allclose(quat_to_matrix((0, 0, H, H)), expected)
    assert quat_equal(matrix_to_quat(expected), (0, 0, H, H))


def test_known_180_deg_about_x_and_normalises() -> None:
    expected = np.diag([1.0, -1.0, -1.0])
    assert np.allclose(quat_to_matrix((2, 0, 0, 0)), expected)
    q = matrix_to_quat(expected)
    assert quat_equal(q, (1, 0, 0, 0)) and q[3] >= 0


def test_multiply_conjugate_equal() -> None:
    a = (0.0, H, 0.0, H)
    assert quat_equal(quat_multiply(a, quat_conjugate(a)), (0, 0, 0, 1))
    assert quat_equal(quat_multiply(a, a), (0, 1, 0, 0))
    assert quat_equal(a, tuple(-v for v in a))
    assert not quat_equal(a, (0, 0, 0, 1))


quats = st.tuples(*[st.floats(-1, 1) for _ in range(4)]).filter(lambda q: sum(v * v for v in q) > 1e-3)


@given(quats, quats)
def test_roundtrip_and_product(a: tuple[float, ...], b: tuple[float, ...]) -> None:
    na = np.asarray(a) / np.linalg.norm(a)
    q = matrix_to_quat(quat_to_matrix(a))
    assert q[3] >= 0
    assert quat_equal(q, na, 1e-6)
    prod = quat_to_matrix(quat_multiply(a, b))
    assert np.allclose(prod, quat_to_matrix(a) @ quat_to_matrix(b), atol=1e-9)
