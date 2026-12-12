"""Write a ``MeshArrays`` (Blender space) as an rdm file with the vendored writer.

Inverse of ``rdm_mesh_reader``; the element encoding rules live in ``vertex_codec``.
"""

from __future__ import annotations

import numpy as np

from ...vendor.annotoolbox_formats.rdmread import NO_INDEX, SJoint, SSkeleton
from ...vendor.annotoolbox_formats.rdmwrite import SRdmMeshData, SRdmSubmesh, write_rdm
from ..errors import WriteError
from .coordinate_system import directions_to_anno, flip_winding, positions_to_anno
from .mesh_arrays import FloatArray, MeshArrays, Submesh
from .rdm_meta import RdmMeta
from .vertex_codec import F32, U8, as_bytes, pack_directions, pack_unorm
from .vertex_format import VertexElement, VertexFormat


def _orthogonal_tangents(n: F32) -> F32:
    """Fallback tangents when the mesh has none: any unit vector perpendicular to the normal."""
    axis = np.where(np.abs(n[:, :1]) < 0.9, np.array([1, 0, 0], np.float32), np.array([0, 1, 0], np.float32))
    t = axis - n * np.einsum("ij,ij->i", n, axis)[:, None]
    length = np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    out: F32 = (t / length).astype(np.float32)
    return out


def _column(el: VertexElement, a: MeshArrays, v: int, dirs: dict[str, F32], used: dict[str, int]) -> U8:
    """The ``(V, size)`` bytes of one vertex element."""
    kind, count = el.kind, el.count
    use = el.usage
    if use == "P":
        p = positions_to_anno(a.positions)
        if count == 4:
            p = np.concatenate([p, np.zeros((v, 1), np.float32)], axis=1)
        return as_bytes(p, kind)
    if use in "NGB":
        d = dirs[use]
        if kind in "bc":
            return pack_directions(d)
        return as_bytes(d, kind)
    if use == "T":
        i = used.get("T", 0)
        used["T"] = i + 1
        uv = np.zeros((v, 2), np.float32)
        if i < len(a.uvs):
            uv = a.uvs[i][:, :2].astype(np.float32).copy()
            uv[:, 1] = 1.0 - uv[:, 1]
        return as_bytes(uv, kind)
    if use == "C":
        i = used.get("C", 0)
        used["C"] = i + 1
        col = a.colors[i].astype(np.float32) if i < len(a.colors) else np.ones((v, 4), np.float32)
        if kind in "bc":
            return pack_unorm(col)
        return as_bytes(col[:, :count], kind)
    if use == "I":
        j = a.joint_indices if a.joint_indices is not None else np.zeros((v, 4), np.uint8)
        return np.ascontiguousarray(j, dtype=np.uint8)
    if use == "W":
        w = a.joint_weights if a.joint_weights is not None else np.tile(np.array([1, 0, 0, 0], np.float32), (v, 1))
        return pack_unorm(w.astype(np.float32))
    raise WriteError(f"cannot encode vertex element {el.code}")


def _vertex_bytes(a: MeshArrays, fmt: VertexFormat) -> bytes:
    v = a.vertex_count
    out = np.zeros((v, fmt.stride), np.uint8)
    n = a.normals.astype(np.float32) if a.normals is not None else np.tile(np.array([0, 0, 1], np.float32), (v, 1))
    t = a.tangents.astype(np.float32) if a.tangents is not None else _orthogonal_tangents(n)
    sign: FloatArray = a.bitangent_signs.astype(np.float32) if a.bitangent_signs is not None else np.ones(v, np.float32)
    b = np.cross(n, t) * sign[:, None]
    dirs = {
        "N": directions_to_anno(n),
        "G": -directions_to_anno(t),  # tangents are stored negated (T = -dP/du)
        "B": directions_to_anno(b),
    }
    used: dict[str, int] = {}
    for i, el in enumerate(fmt.elements):
        key = f"{el.code}_{i}"
        if el.usage in "PNGBTCIW":
            block = _column(el, a, v, dirs, used)
        elif key in a.extra and a.extra[key].shape == (v, el.size):
            block = a.extra[key]
        else:
            block = np.zeros((v, el.size), np.uint8)
        if block.shape != (v, el.size):
            raise WriteError(f"vertex element {el.code} has {block.shape}, expected {(v, el.size)}")
        out[:, el.offset : el.offset + el.size] = block
    return out.tobytes()


def _skeletons(meta: RdmMeta) -> list[SSkeleton]:
    return [
        SSkeleton(
            [SJoint(j.name, j.position, j.rotation, j.parent, j.box_min, j.box_max) for j in s.joints],
            s.word,
            s.extra,
        )
        for s in meta.skeletons
    ]


def write_rdm_mesh(arrays: MeshArrays, fmt: VertexFormat, material_count: int, meta: RdmMeta | None) -> bytes:
    """Encode one mesh as an rdm file.

    ``meta`` (from ``RdmMeta.from_content``) supplies header size, export info, material records and skeletons;
    ``None`` writes defaults for a new mesh. Missing materials are named ``material<i>`` with no texture. Raises
    ``WriteError`` for an empty mesh or a submesh naming a material beyond ``material_count``.
    """
    meta = meta or RdmMeta()
    v = arrays.vertex_count
    if v == 0 or arrays.corner_vertex.size == 0:
        raise WriteError("mesh has no triangles")
    if int(arrays.corner_vertex.max()) >= v or int(arrays.corner_vertex.min()) < 0:
        raise WriteError("triangle index out of range")
    subs = arrays.submeshes or []
    if not subs:
        subs = [Submesh(0, int(arrays.corner_vertex.size), 0)]
    count = max(material_count, len(meta.material_names), 1)
    if any(
        s.first_corner < 0 or s.corner_count < 0 or s.first_corner + s.corner_count > arrays.corner_vertex.size
        for s in subs
    ):
        raise WriteError("submesh range exceeds index count")
    if arrays.joint_weights is not None and (arrays.joint_weights.ndim != 2 or arrays.joint_weights.shape[1] != 4):
        raise WriteError("joint_weights must have 4 columns")
    if any(s.material_index >= count or s.material_index < 0 for s in subs):
        raise WriteError(f"submesh material index exceeds material count {count}")
    names = [meta.material_names[i] if i < len(meta.material_names) else f"material{i}" for i in range(count)]
    textures = [meta.material_textures[i] if i < len(meta.material_textures) else "" for i in range(count)]
    words = [meta.material_words[i] if i < len(meta.material_words) else NO_INDEX for i in range(count)]

    positions = positions_to_anno(arrays.positions)
    if fmt.elements and fmt.elements[0].kind == "h":
        positions = positions.astype(np.float16).astype(np.float32)
    lo, hi = positions.min(axis=0), positions.max(axis=0)
    bbox = (float(lo[0]), float(lo[1]), float(lo[2]), float(hi[0]), float(hi[1]), float(hi[2]))

    skeleton = meta.skeleton_index if fmt.has("I") else None
    skeletons = _skeletons(meta)
    if skeleton is not None and skeleton >= len(skeletons):
        skeleton = None
    if meta.bones_per_vertex is not None and fmt.has("I"):
        bpv = meta.bones_per_vertex
    elif fmt.has("I"):
        w = arrays.joint_weights
        bpv = 1 if w is None or not fmt.has("W") else int(np.clip(((w > 0).any(axis=0) * np.arange(1, 5)).max(), 1, 4))
    else:
        bpv = 0
    indices = flip_winding(arrays.corner_vertex.astype(np.int64))
    data = SRdmMeshData(
        meta.mesh_name,
        _vertex_bytes(arrays, fmt),
        fmt.stride,
        fmt.to_vendor(),
        [int(i) for i in indices],
        names,
        [SRdmSubmesh(s.first_corner, s.corner_count, s.material_index) for s in subs],
        bbox,
        meta.source,
        meta.exporter,
        skeleton,
        bpv,
        textures,
        None,
        words,
    )
    try:
        return write_rdm(
            data,
            skeletons=skeletons if skeleton is not None else (),
            header1_size=meta.header1_size,
            export_path=meta.export_path,
            header1_floats=meta.header1_floats,
        )
    except ValueError as exc:
        raise WriteError(f"cannot write rdm: {exc}") from exc
