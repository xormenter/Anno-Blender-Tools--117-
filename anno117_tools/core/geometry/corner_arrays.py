"""Per-corner mesh data as the Blender extractor produces it (input of the vertex welder)."""

from __future__ import annotations

from dataclasses import dataclass, field

from .mesh_arrays import ByteArray, FloatArray, IntArray


@dataclass(slots=True)
class CornerArrays:
    """Triangulated mesh in BLENDER space, one entry per triangle corner (``C`` = 3 x triangles)."""

    positions: FloatArray  # (V, 3) mesh vertices
    corner_vertex: IntArray  # (C,) corner -> vertex index, Blender winding
    corner_normals: FloatArray  # (C, 3)
    triangle_material: IntArray  # (C // 3,) material slot index
    corner_tangents: FloatArray | None = None  # (C, 3)
    corner_bitangent_signs: FloatArray | None = None  # (C,)
    corner_uvs: list[FloatArray] = field(default_factory=list)  # (C, 2) each, Blender UV convention
    corner_colors: list[FloatArray] = field(default_factory=list)  # (C, 4) each, 0..1
    vertex_joints: ByteArray | None = None  # (V, 4)
    vertex_weights: FloatArray | None = None  # (V, 4)
