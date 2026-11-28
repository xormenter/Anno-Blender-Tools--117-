"""Structure-of-arrays mesh in BLENDER space (coordinate change already applied)."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float32]
IntArray = npt.NDArray[np.int32]
ByteArray = npt.NDArray[np.uint8]


@dataclass(frozen=True, slots=True)
class Submesh:
    first_corner: int  # index into corner_vertex (multiple of 3)
    corner_count: int  # multiple of 3
    material_index: int


@dataclass(slots=True)
class MeshArrays:
    positions: FloatArray  # (V, 3)
    corner_vertex: IntArray  # (C,) triangle corners, Blender winding
    normals: FloatArray | None = None  # (V, 3) unit
    tangents: FloatArray | None = None  # (V, 3)
    bitangent_signs: FloatArray | None = None  # (V,) +1 / -1
    uvs: list[FloatArray] = field(default_factory=list)  # each (V, 2), Blender UV convention
    colors: list[FloatArray] = field(default_factory=list)  # each (V, 4) in 0..1
    joint_indices: ByteArray | None = None  # (V, 4)
    joint_weights: FloatArray | None = None  # (V, 4)
    submeshes: list[Submesh] = field(default_factory=list)
    extra: dict[str, ByteArray] = field(default_factory=dict)  # unknown vertex elements: name -> (V, nbytes)

    @property
    def vertex_count(self) -> int:
        return int(self.positions.shape[0])

    @property
    def triangle_count(self) -> int:
        return int(self.corner_vertex.shape[0] // 3)
