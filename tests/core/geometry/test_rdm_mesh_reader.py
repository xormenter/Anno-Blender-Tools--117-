from __future__ import annotations

import os
import random
import struct
import time
from pathlib import Path

import numpy as np
import pytest

from anno117_tools.core.errors import ReadError
from anno117_tools.core.geometry.rdm_mesh_reader import read_rdm_meshes
from anno117_tools.core.geometry.vertex_format import VertexFormat
from anno117_tools.vendor.annotoolbox_formats.rdmread import SJoint, SSkeleton, read_rdm
from anno117_tools.vendor.annotoolbox_formats.rdmwrite import SRdmMeshData, SRdmSubmesh, pack_direction, write_rdm


def _mesh(
    fmt: str,
    verts: list[bytes],
    indices: list[int],
    subs: list[SRdmSubmesh] | None = None,
    bpv: int = 0,
    skeleton: int | None = None,
) -> SRdmMeshData:
    vf = VertexFormat.parse(fmt)
    return SRdmMeshData(
        name="m",
        vertices=b"".join(verts),
        stride=vf.stride,
        attributes=vf.to_vendor(),
        indices=indices,
        materials=["a", "b"],
        submeshes=subs or [SRdmSubmesh(0, len(indices), 0)],
        bbox=(0.0, 0.0, 0.0, 1.0, 1.0, 1.0),
        bones_per_vertex=bpv,
        skeleton=skeleton,
    )


def _h(*v: float) -> bytes:
    return struct.pack(f"<{len(v)}e", *v)


def test_static_decode() -> None:
    n = pack_direction(0, 1, 0)
    t = pack_direction(0, 0, 1)  # stored T; the real tangent is the negation
    b = pack_direction(1, 0, 0)
    verts = [
        _h(1, 2, 3, 1) + n + t + b + _h(0.25, 0.75),
        _h(4, 5, 6, 1) + n + t + b + _h(0.5, 0.0),
        _h(7, 8, 9, 1) + n + t + b + _h(1.0, 1.0),
    ]
    data = write_rdm(_mesh("P4h_N4b_G4b_B4b_T2h", verts, [0, 1, 2], [SRdmSubmesh(0, 3, 1)]))
    content = read_rdm_meshes(data)
    assert content.material_count == 2 and not content.skeletons
    m = content.meshes[0]
    a = m.arrays
    assert m.vertex_format.name == "P4h_N4b_G4b_B4b_T2h"
    assert a.positions.tolist() == [[1, 3, 2], [4, 6, 5], [7, 9, 8]]  # (x, z, y)
    assert a.corner_vertex.tolist() == [0, 2, 1]  # winding flipped
    assert a.submeshes[0].material_index == 1 and a.submeshes[0].corner_count == 3
    assert a.normals is not None and np.allclose(a.normals[0], [0, 0, 1], atol=0.01)  # anno +Y -> blender +Z
    assert a.tangents is not None and np.allclose(a.tangents[0], [0, -1, 0], atol=0.01)
    assert a.bitangent_signs is not None and a.bitangent_signs.shape == (3,)
    assert abs(float(a.bitangent_signs[0])) == 1.0
    assert len(a.uvs) == 1
    assert np.allclose(a.uvs[0], [[0.25, 0.25], [0.5, 1.0], [1.0, 0.0]])
    assert a.joint_indices is None and not a.colors
    assert content.source.meshes[0].vertex_count == 3


def test_colours() -> None:
    n = pack_direction(0, 1, 0)
    fmt = "P4h_N4b_G4b_B4b_T2h_C4b_C4b"
    verts = [_h(0, 0, 0, 1) + n * 3 + _h(0, 0) + bytes([255, 0, 51, 255]) + bytes([0, 255, 0, 255])] * 3
    c = read_rdm_meshes(write_rdm(_mesh(fmt, verts, [0, 1, 2]))).meshes[0].arrays
    assert len(c.colors) == 2
    assert np.allclose(c.colors[0][0], [1, 0, 0.2, 1])


def test_weights_and_skeleton() -> None:
    n = pack_direction(0, 1, 0)
    fmt = "P4h_N4b_G4b_B4b_T2h_I4b_W4b"
    verts = [_h(0, 0, 0, 1) + n * 3 + _h(0, 0) + bytes([1, 2, 0, 0]) + bytes([204, 51, 0, 0])] * 3
    sk = SSkeleton([SJoint("root", (0, 1, 2), (0.1, 0.2, 0.3, 0.9), None, (0, 0, 0), (1, 1, 1))], 0)
    content = read_rdm_meshes(write_rdm(_mesh(fmt, verts, [0, 1, 2], bpv=3, skeleton=0), skeletons=[sk]))
    a = content.meshes[0].arrays
    assert a.joint_indices is not None and a.joint_indices[0].tolist() == [1, 2, 0, 0]
    assert a.joint_weights is not None and np.allclose(a.joint_weights[0], [0.8, 0.2, 0, 0])
    assert content.meshes[0].skeleton_index == 0
    j = content.skeletons[0].joints[0]
    assert j.name == b"root" and j.parent == -1
    assert j.bind_position == (0.0, 2.0, 1.0)
    # conjugate (-0.1,-0.2,-0.3,0.9), then (x,y,z,w) -> (-x,-z,-y,w)
    assert j.bind_rotation == pytest.approx((0.1, 0.3, 0.2, 0.9))


def test_single_bone_weights() -> None:
    n = pack_direction(0, 1, 0)
    fmt = "P4h_N4b_G4b_B4b_T2h_I4b"
    verts = [_h(0, 0, 0, 1) + n * 3 + _h(0, 0) + bytes([3, 0, 0, 0])] * 3
    sk = SSkeleton([SJoint("r", (0, 0, 0), (0, 0, 0, 1), None, (0, 0, 0), (1, 1, 1))], 0)
    a = read_rdm_meshes(write_rdm(_mesh(fmt, verts, [0, 1, 2], bpv=1, skeleton=0), skeletons=[sk])).meshes[0].arrays
    assert a.joint_weights is not None and a.joint_weights[0].tolist() == [1, 0, 0, 0]


def test_bad_data_raises() -> None:
    with pytest.raises(ReadError):
        read_rdm_meshes(b"not an rdm")


def test_float_cloth() -> None:
    fmt = "P3f_T2f_C4c"
    v = struct.pack("<3f2f", 1, 2, 3, 0.5, 0.25) + bytes([10, 20, 30, 40])
    a = read_rdm_meshes(write_rdm(_mesh(fmt, [v] * 3, [0, 1, 2]))).meshes[0].arrays
    assert a.positions[0].tolist() == [1, 3, 2]
    assert a.uvs[0][0].tolist() == [0.5, 0.75]
    assert np.allclose(a.colors[0][0], np.array([10, 20, 30, 40]) / 255)


@pytest.mark.slow
def test_performance_200k() -> None:
    if not os.environ.get("ANNO117_SLOW"):
        pytest.skip("ANNO117_SLOW not set")
    rng = np.random.default_rng(1)
    count = 200_000
    fmt = "P4h_N4b_G4b_B4b_T2h"
    stride = VertexFormat.parse(fmt).stride
    buf = rng.integers(0, 255, size=(count, stride), dtype=np.uint8)
    buf[:, 0:8] = np.frombuffer(rng.random((count, 4)).astype("<f2").tobytes(), np.uint8).reshape(count, 8)
    buf[:, 16:20] = np.frombuffer(rng.random((count, 2)).astype("<f2").tobytes(), np.uint8).reshape(count, 4)
    idx = rng.integers(0, count, size=count * 3).tolist()
    data = write_rdm(_mesh(fmt, [buf.tobytes()], idx))
    t0 = time.perf_counter()
    c = read_rdm_meshes(data)
    dt = time.perf_counter() - t0
    print(f"decode 200k: {dt:.3f}s")
    assert c.meshes[0].arrays.vertex_count == count
    assert dt < 0.3, dt


@pytest.mark.corpus
def test_corpus_decodes() -> None:
    root = Path(os.environ["ANNO117_GAME_DIR"])
    files = sorted(root.rglob("*.rdm"))
    random.Random(13).shuffle(files)
    done = 0
    for p in files[:200]:
        data = p.read_bytes()
        src = read_rdm(data)
        content = read_rdm_meshes(data)
        for sm, m in zip(src.meshes, content.meshes, strict=True):
            box = sm.computed_bounds()
            if box is None:
                continue
            lo = np.array([box[0], box[2], box[1]])
            hi = np.array([box[3], box[5], box[4]])
            assert np.allclose(m.arrays.positions.min(axis=0), lo, atol=1e-3), p
            assert np.allclose(m.arrays.positions.max(axis=0), hi, atol=1e-3), p
        done += 1
    assert done > 0
