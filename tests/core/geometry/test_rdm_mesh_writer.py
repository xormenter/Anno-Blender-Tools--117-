from __future__ import annotations

import os
import random
from pathlib import Path

import numpy as np
import pytest

from anno117_tools.core.errors import ReadError, WriteError
from anno117_tools.core.geometry.corner_arrays import CornerArrays
from anno117_tools.core.geometry.mesh_arrays import MeshArrays
from anno117_tools.core.geometry.rdm_mesh_reader import RdmContent, read_rdm_meshes
from anno117_tools.core.geometry.rdm_mesh_writer import write_rdm_mesh
from anno117_tools.core.geometry.rdm_meta import RdmMeta
from anno117_tools.core.geometry.vertex_format import VertexFormat
from anno117_tools.core.geometry.vertex_welder import weld
from tests.core.geometry._mesh_helpers import cube_corners, expand

STATIC = "P4h_N4b_G4b_B4b_T2h"


def _roundtrip(a: MeshArrays, fmt: VertexFormat, content: RdmContent | None, mats: int) -> tuple[bytes, RdmContent]:
    meta = RdmMeta.from_content(content) if content else None
    data = write_rdm_mesh(weld(expand(a), fmt), fmt, mats, meta)
    return data, read_rdm_meshes(data)


def _same_geometry(a: MeshArrays, b: MeshArrays, atol: float = 2e-3) -> None:
    """Same triangle set per submesh, compared by corner attributes (vertex order may differ)."""
    assert [(s.first_corner, s.corner_count, s.material_index) for s in a.submeshes] == [
        (s.first_corner, s.corner_count, s.material_index) for s in b.submeshes
    ]
    ca, cb = expand(a), expand(b)
    assert np.allclose(ca.positions[ca.corner_vertex], cb.positions[cb.corner_vertex], atol=atol)
    assert np.allclose(ca.corner_normals, cb.corner_normals, atol=0.02)
    for ua, ub in zip(ca.corner_uvs, cb.corner_uvs, strict=True):
        assert np.allclose(ua, ub, atol=2e-3)


def test_write_read_cube() -> None:
    fmt = VertexFormat.parse(STATIC)
    a = weld(cube_corners((0, 1) * 6), fmt)
    data = write_rdm_mesh(a, fmt, 2, None)
    c = read_rdm_meshes(data)
    assert c.material_count == 2
    b = c.meshes[0].arrays
    assert b.vertex_count == a.vertex_count
    _same_geometry(a, b)
    assert b.tangents is not None and np.allclose(b.tangents, a.tangents, atol=0.02)
    assert b.bitangent_signs is not None and np.all(b.bitangent_signs == 1.0)


def test_roundtrip_is_byte_identical_with_meta() -> None:
    fmt = VertexFormat.parse("P4h_N4b_T2h_C4b")
    c = cube_corners((0, 1) * 6)
    c.corner_colors = [np.full((36, 4), 0.5, np.float32)]
    first = write_rdm_mesh(weld(c, fmt), fmt, 2, None)
    content = read_rdm_meshes(first)
    second, content2 = _roundtrip(content.meshes[0].arrays, fmt, content, 2)
    assert second == first
    assert RdmMeta.from_content(content2) == RdmMeta.from_content(content)


def test_roundtrip_with_derived_bitangent_is_stable_within_one_step() -> None:
    """The bitangent is re-derived from N, T and the sign, so a packed byte may move by one step once."""
    fmt = VertexFormat.parse(STATIC)
    first = write_rdm_mesh(weld(cube_corners((0, 1) * 6), fmt), fmt, 2, None)
    content = read_rdm_meshes(first)
    second, content2 = _roundtrip(content.meshes[0].arrays, fmt, content, 2)
    diff = np.frombuffer(first, np.uint8).astype(int) - np.frombuffer(second, np.uint8).astype(int)
    assert len(first) == len(second) and np.abs(diff).max() <= 1
    third, _ = _roundtrip(content2.meshes[0].arrays, fmt, content2, 2)
    assert third == second


def test_negative_bitangent_sign_roundtrip() -> None:
    fmt = VertexFormat.parse(STATIC)
    c = cube_corners()
    c.corner_bitangent_signs[:] = -1.0
    data = write_rdm_mesh(weld(c, fmt), fmt, 1, None)
    b = read_rdm_meshes(data).meshes[0].arrays
    assert b.bitangent_signs is not None and np.all(b.bitangent_signs == -1.0)


def test_meta_preserves_header_and_materials() -> None:
    fmt = VertexFormat.parse(STATIC)
    meta = RdmMeta(
        header1_size=0x30,
        export_path="x/y.fbx",
        header1_floats=(0.5, 0.25),
        source="src",
        exporter="exp",
        mesh_name="roof_lod0",
        material_names=("a", "b"),
        material_textures=("t1", ""),
        material_words=(5, 0xFFFFFFFF),
    )
    data = write_rdm_mesh(weld(cube_corners((0, 1) * 6), fmt), fmt, 2, meta)
    src = read_rdm_meshes(data).source
    assert src.header1_size == 0x30 and src.export_path == "x/y.fbx" and src.header1_floats == (0.5, 0.25)
    assert (src.source, src.exporter, src.meshes[0].name) == ("src", "exp", "roof_lod0")
    assert [(m.name, m.texture, m.word8) for m in src.materials] == [("a", "t1", 5), ("b", "", 0xFFFFFFFF)]
    again = RdmMeta.from_json(RdmMeta.from_content(read_rdm_meshes(data)).to_json())
    assert again == RdmMeta.from_content(read_rdm_meshes(data))


def test_skinned_roundtrip_with_skeleton() -> None:
    fmt = VertexFormat.parse("P4h_N4b_G4b_B4b_T2h_I4b_W4b")
    c = cube_corners()
    c.vertex_joints = np.tile(np.array([0, 1, 0, 0], np.uint8), (8, 1))
    c.vertex_weights = np.tile(np.array([0.5, 0.5, 0, 0], np.float32), (8, 1))
    first = write_rdm_mesh(weld(c, fmt), fmt, 1, None)
    from anno117_tools.vendor.annotoolbox_formats.rdmread import SJoint, SSkeleton, read_rdm
    from anno117_tools.vendor.annotoolbox_formats.rdmwrite import SRdmMeshData, SRdmSubmesh, write_rdm

    src = read_rdm(first).meshes[0]
    sk = SSkeleton(
        [
            SJoint("root", (0, 0, 0), (0, 0, 0, 1), None, (0, 0, 0), (1, 1, 1)),
            SJoint("b1", (0, 1, 0), (0, 0, 0, 1), 0, (0, 0, 0), (1, 1, 1)),
        ],
        7,
    )
    data = SRdmMeshData(
        "m",
        src.vertices,
        src.stride,
        src.elements,
        src.indices,
        ["mat"],
        [SRdmSubmesh(0, len(src.indices), 0)],
        src.bbox,
        skeleton=0,
        bones_per_vertex=3,
    )
    with_skel = write_rdm(data, skeletons=[sk])
    content = read_rdm_meshes(with_skel)
    meta = RdmMeta.from_content(content)
    assert meta.skeleton_index == 0 and meta.bones_per_vertex == 3 and len(meta.skeletons[0].joints) == 2
    out = write_rdm_mesh(weld(expand(content.meshes[0].arrays), fmt), fmt, 1, meta)
    assert RdmMeta.from_content(read_rdm_meshes(out)) == meta and len(out) == len(with_skel)
    b = read_rdm_meshes(out)
    assert b.meshes[0].arrays.joint_indices is not None
    assert len(b.skeletons[0].joints) == 2 and b.skeletons[0].joints[1].parent == 0


def test_u32_indices_for_large_meshes() -> None:
    fmt = VertexFormat.parse("P4h")
    n = 70000
    pos = np.zeros((n, 3), np.float32)
    pos[:, 0] = np.arange(n) % 1000
    cv = np.arange(n, dtype=np.int32)[: n - n % 3]
    a = MeshArrays(positions=pos, corner_vertex=cv)
    a.submeshes = []
    data = write_rdm_mesh(a, fmt, 1, None)
    c = read_rdm_meshes(data)
    assert c.meshes[0].arrays.vertex_count == n
    assert int(c.meshes[0].arrays.corner_vertex.max()) == len(cv) - 1


def test_fallbacks_for_missing_streams() -> None:
    fmt = VertexFormat.parse("P4h_N4b_G4b_B4b_T2h_C4b")
    a = MeshArrays(
        positions=np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], np.float32), corner_vertex=np.array([0, 1, 2], np.int32)
    )
    b = read_rdm_meshes(write_rdm_mesh(a, fmt, 1, None)).meshes[0].arrays
    assert b.normals is not None and np.allclose(b.normals, [[0, 0, 1]] * 3, atol=0.01)
    assert b.tangents is not None and np.allclose(np.einsum("ij,ij->i", b.normals, b.tangents), 0, atol=0.02)
    assert np.allclose(b.colors[0], 1.0)


def test_float_cloth_format() -> None:
    fmt = VertexFormat.parse("P3f_N3f_G3f_B3f_T2f_C4c")
    c = cube_corners()
    c.corner_colors = [np.full((36, 4), 0.5, np.float32)]
    first = write_rdm_mesh(weld(c, fmt), fmt, 1, None)
    a = read_rdm_meshes(first).meshes[0].arrays
    assert np.allclose(a.colors[0], 128 / 255, atol=1e-6)
    _same_geometry(weld(c, fmt), a, atol=1e-6)


def test_errors() -> None:
    fmt = VertexFormat.parse(STATIC)
    a = weld(cube_corners((5,) * 12), fmt)
    with pytest.raises(WriteError):
        write_rdm_mesh(a, fmt, 2, None)
    empty = MeshArrays(positions=np.zeros((0, 3), np.float32), corner_vertex=np.zeros(0, np.int32))
    with pytest.raises(WriteError):
        write_rdm_mesh(empty, fmt, 1, None)
    bad = MeshArrays(positions=np.zeros((3, 3), np.float32), corner_vertex=np.array([0, 1, 9], np.int32))
    with pytest.raises(WriteError):
        write_rdm_mesh(bad, fmt, 1, None)
    with pytest.raises(ReadError):
        RdmMeta.from_json("{not json")
    assert isinstance(cube_corners(), CornerArrays)


@pytest.mark.corpus
def test_corpus_static_roundtrip() -> None:
    root = Path(os.environ["ANNO117_GAME_DIR"])
    files = sorted(root.rglob("*lod0.rdm"))
    random.Random(18).shuffle(files)
    done = 0
    for p in files:
        if done >= 100:
            break
        content = read_rdm_meshes(p.read_bytes())
        if len(content.meshes) != 1 or content.skeletons or content.meshes[0].arrays.extra:
            continue
        m = content.meshes[0]
        if m.arrays.normals is None or m.arrays.vertex_count > 60000:
            continue
        data = write_rdm_mesh(
            weld(expand(m.arrays), m.vertex_format),
            m.vertex_format,
            content.material_count,
            RdmMeta.from_content(content),
        )
        back = read_rdm_meshes(data).meshes[0].arrays
        ta, tb = _triangles_by_material(m.arrays), _triangles_by_material(back)
        assert sorted(ta) == sorted(tb), p
        for k in ta:
            assert ta[k].shape == tb[k].shape, p
            assert np.allclose(ta[k][:, :9], tb[k][:, :9], atol=2e-3), p
            assert np.allclose(ta[k][:, 18:], tb[k][:, 18:], atol=2e-3), p
        done += 1
    assert done > 0


def _triangles_by_material(a: MeshArrays) -> dict[int, np.ndarray]:  # type: ignore[type-arg]
    """Per material slot: one row per triangle (positions, normals, UVs of its corners), sorted by position."""
    c = expand(a)
    pos = c.positions[c.corner_vertex].reshape(-1, 9)
    parts = [pos, c.corner_normals.reshape(-1, 9)] + [u.reshape(-1, 6) for u in c.corner_uvs]
    rows = np.concatenate(parts, axis=1)
    out: dict[int, np.ndarray] = {}  # type: ignore[type-arg]
    for s in a.submeshes:
        t = rows[s.first_corner // 3 : (s.first_corner + s.corner_count) // 3]
        out[s.material_index] = t[np.lexsort(np.round(t[:, :9], 2).T[::-1])]
    return out


def test_triangles_by_material_helper() -> None:
    fmt = VertexFormat.parse(STATIC)
    a = weld(cube_corners((1, 0) * 6), fmt)
    t = _triangles_by_material(a)
    assert sorted(t) == [0, 1] and t[0].shape[0] == 6
