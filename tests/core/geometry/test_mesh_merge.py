from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from anno117_tools.core.geometry.mesh_arrays import MeshArrays, Submesh
from anno117_tools.core.geometry.mesh_merge import merge_meshes
from anno117_tools.core.geometry.rdm_mesh_reader import RdmMesh, read_rdm_meshes
from anno117_tools.core.geometry.vertex_format import VertexFormat

FMT = VertexFormat.parse("P4h_N4b_G4b_B4b_T2h")


def quad(x: float, material: int) -> RdmMesh:
    arrays = MeshArrays(
        positions=np.array([[x, 0, 0], [x + 1, 0, 0], [x + 1, 1, 0], [x, 1, 0]], np.float32),
        corner_vertex=np.array([0, 1, 2, 0, 2, 3], np.int32),
        normals=np.tile(np.array([0, 0, 1], np.float32), (4, 1)),
        uvs=[np.zeros((4, 2), np.float32)],
        submeshes=[Submesh(0, 6, material)],
    )
    return RdmMesh(arrays, FMT, None, 0)


def test_single_mesh_is_returned_unchanged() -> None:
    mesh = quad(0, 0)
    assert merge_meshes([mesh]) is mesh
    assert merge_meshes([]) is None


def test_meshes_are_joined_with_shifted_indices_and_submeshes() -> None:
    merged = merge_meshes([quad(0, 0), quad(5, 1)])
    assert merged is not None
    a = merged.arrays
    assert a.vertex_count == 8 and a.triangle_count == 4
    assert a.corner_vertex.tolist() == [0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7]
    assert a.submeshes == [Submesh(0, 6, 0), Submesh(6, 6, 1)]
    assert a.positions[4].tolist() == [5, 0, 0]
    assert a.normals is not None and a.normals.shape == (8, 3)
    assert len(a.uvs) == 1 and a.uvs[0].shape == (8, 2)


def test_different_layouts_are_not_joined() -> None:
    other = quad(5, 0)
    other = RdmMesh(replace(other.arrays, uvs=[]), FMT, None, 0)
    assert merge_meshes([quad(0, 0), other]) is None


@pytest.mark.corpus
def test_multi_mesh_prop_is_joined(game_dir: Path) -> None:
    path = game_dir / "data/base/graphics/library/props/storage/market/rdm/market_desk_11.rdm"
    if not path.is_file():
        pytest.skip("market_desk_11.rdm not unpacked")
    content = read_rdm_meshes(path.read_bytes())
    merged = merge_meshes(content.meshes)
    assert merged is not None
    assert merged.arrays.vertex_count == sum(m.arrays.vertex_count for m in content.meshes)
    assert {s.material_index for s in merged.arrays.submeshes} == {0, 1}
