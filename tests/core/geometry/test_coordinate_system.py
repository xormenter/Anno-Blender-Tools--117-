from __future__ import annotations

import math

import numpy as np
from hypothesis import given
from hypothesis import strategies as st

from anno117_tools.core.domain.transform import Transform
from anno117_tools.core.geometry import coordinate_system as cs
from anno117_tools.core.geometry.quaternion import quat_equal, quat_to_matrix

H = math.sqrt(0.5)


def test_constants() -> None:
    assert cs.COORD_VERSION == 1
    assert np.isclose(np.linalg.det(cs.BASIS), -1.0)
    assert np.array_equal(cs.BASIS @ cs.BASIS, np.eye(3))


def test_identity() -> None:
    assert np.allclose(cs.transform_to_blender_matrix(Transform()), np.eye(4))
    assert cs.blender_matrix_to_transform(np.eye(4)) == Transform()


def test_axes() -> None:
    p = np.array([[0, 1, 0], [0, 0, 1], [1, 2, 3]], dtype=np.float64)
    b = cs.positions_to_blender(p)
    assert b.dtype == np.float32
    assert b.tolist() == [[0, 0, 1], [0, 1, 0], [1, 3, 2]]
    assert np.array_equal(cs.positions_to_anno(b), p)
    assert np.array_equal(cs.directions_to_anno(cs.directions_to_blender(p)), p)


def test_matrix_components() -> None:
    t = Transform((1, 2, 3), (0, H, 0, H), 2.0, (1, 2, 3))
    b = cs.transform_to_blender_matrix(t)
    assert np.allclose(b[:3, 3], [1, 3, 2])
    r = cs.BASIS @ quat_to_matrix(t.rotation) @ cs.BASIS
    assert np.allclose(b[:3, :3], r * np.array([2, 6, 4]))


def test_yaw_sign() -> None:
    # 90 deg about Anno +Y == -90 deg about Blender +Z
    b = cs.transform_to_blender_matrix(Transform(rotation=(0, H, 0, H)))
    rz = cs.euler_y_degrees_to_blender_z(90.0)
    assert math.isclose(rz, -math.pi / 2)
    c, s = math.cos(rz), math.sin(rz)
    assert np.allclose(b[:3, :3], [[c, -s, 0], [s, c, 0], [0, 0, 1]])
    assert math.isclose(cs.blender_z_to_euler_y_degrees(rz), 90.0)
    qb = cs.rotation_to_blender((0, H, 0, H))
    assert quat_equal(qb, (0, 0, -H, H))
    assert np.allclose(quat_to_matrix(qb), b[:3, :3])
    assert cs.rotation_to_anno(qb) == (0, H, 0, H)


def test_winding() -> None:
    pa = np.array([[0, 0, 0], [1, 0, 0], [0, 0, 1]], dtype=np.float64)
    idx = np.array([0, 1, 2])
    na = np.cross(pa[1] - pa[0], pa[2] - pa[0])
    pb = cs.positions_to_blender(pa).astype(np.float64)
    f = cs.flip_winding(idx)
    assert f.tolist() == [0, 2, 1]
    nb = np.cross(pb[f[1]] - pb[f[0]], pb[f[2]] - pb[f[0]])
    assert np.allclose(nb, cs.directions_to_blender(na[None])[0])
    assert cs.flip_winding(np.arange(6).reshape(2, 3)).tolist() == [[0, 2, 1], [3, 5, 4]]


def test_negative_zero() -> None:
    p = np.array([[-0.0, 1.0, -0.0]])
    b = cs.positions_to_blender(p)
    assert np.signbit(b).tolist() == [[True, True, False]]
    assert np.signbit(cs.positions_to_anno(b)).tolist() == [[True, False, True]]


def test_previous_sign_and_split() -> None:
    prev = Transform((1, 2, 3), (0, -H, 0, -H), 2.0, (1, 1, 1))
    m = cs.transform_to_blender_matrix(prev)
    m2 = m.copy()
    m2[0, 3] += 1.0
    t = cs.blender_matrix_to_transform(m2, prev)
    assert t.rotation[3] < 0
    assert math.isclose(t.scale, 2.0)
    nu = Transform(scale=2.0, non_uniform_scale=(1, 2, 3))
    t2 = cs.blender_matrix_to_transform(cs.transform_to_blender_matrix(nu) * 1.0001, nu)
    assert t2.scale == 2.0


def test_mirror_and_shear_do_not_crash() -> None:
    m = np.diag([-1.0, 1.0, 1.0, 1.0])
    t = cs.blender_matrix_to_transform(m)
    assert np.allclose(cs.transform_to_blender_matrix(t), m)
    sh = np.eye(4)
    sh[0, 1] = 0.5
    t = cs.blender_matrix_to_transform(sh)
    assert math.isclose(sum(v * v for v in t.rotation), 1.0)


unit = st.floats(-1, 1)
quat = st.tuples(unit, unit, unit, unit).filter(lambda q: sum(v * v for v in q) > 1e-2)


@st.composite
def transforms(draw: st.DrawFn) -> Transform:
    q = np.asarray(draw(quat))
    q = q / np.linalg.norm(q)
    pos = draw(st.tuples(*[st.floats(-1000, 1000)] * 3))
    nus = draw(st.tuples(*[st.floats(0.1, 10)] * 3))
    return Transform(pos, tuple(float(v) for v in q), draw(st.floats(0.01, 100)), nus)  # type: ignore[arg-type]


@given(transforms())
def test_roundtrip(t: Transform) -> None:
    m = cs.transform_to_blender_matrix(t)
    back = cs.blender_matrix_to_transform(m)
    m2 = cs.transform_to_blender_matrix(back)
    assert np.max(np.abs(m2 - m)) <= 1e-5 * max(1.0, float(np.max(np.abs(m))))
    assert cs.blender_matrix_to_transform(m, t) is t
