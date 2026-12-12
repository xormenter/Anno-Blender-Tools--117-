"""Fast numpy decoding of rdm meshes into Blender-space ``MeshArrays``.

Rules for packed directions, tangent negation and UV v follow anno-toolbox (MIT), models/rdmmesh.py and
formats/rdmglb.py.
"""

from __future__ import annotations

import functools
import logging
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from ...vendor.annotoolbox_formats.rdmread import (
    KEYFRAME,
    CRdmReadError,
    SKeyBlock,
    SMesh,
    SRdmFile,
    SSkeleton,
    read_rdm,
    read_rdm_key_blocks,
)
from ..errors import ReadError
from .animation_clip import AnimationClip
from .coordinate_system import directions_to_blender, flip_winding, positions_to_blender
from .mesh_arrays import MeshArrays, Submesh
from .quaternion import quat_conjugate
from .skeleton import Joint, Skeleton
from .vertex_format import VertexFormat

log = logging.getLogger(__name__)

_DTYPES: dict[int, str] = {2: "<u2", 3: "<i2", 6: "<f2", 7: "<f4"}
F32 = npt.NDArray[np.float32]


@dataclass(frozen=True, slots=True)
class RdmMesh:
    """One decoded mesh."""

    arrays: MeshArrays
    vertex_format: VertexFormat
    skeleton_index: int | None
    bones_per_vertex: int


@dataclass(slots=True)
class RdmContent:
    """Everything decoded from one rdm file."""

    meshes: list[RdmMesh]
    skeletons: list[Skeleton]
    material_count: int
    source: SRdmFile


def _unit(v: F32) -> F32:
    length = np.linalg.norm(v, axis=1, keepdims=True)
    return np.where(length > 1e-9, v / np.maximum(length, 1e-9), np.float32(0.0)).astype(np.float32)


def _decode_skeleton(sk: SSkeleton) -> Skeleton:
    joints = []
    for j in sk.joints:
        pos = positions_to_blender(np.asarray([j.position], dtype=np.float32))[0]
        # stored as the conjugate; un-conjugate, then M R M^-1: (x, y, z, w) -> (-x, -z, -y, w)
        x, y, z, w = quat_conjugate(j.rotation)
        joints.append(
            Joint(
                j.name.encode("latin-1", "replace"),
                -1 if j.parent is None else int(j.parent),
                (float(pos[0]), float(pos[1]), float(pos[2])),
                (-x, -z, -y, w),
            )
        )
    return Skeleton(tuple(joints))


def _decode_mesh(mesh: SMesh) -> RdmMesh:
    fmt = VertexFormat.from_vendor(mesh.elements)
    v = mesh.vertex_count
    if sum(ve.size for ve in fmt.elements) > mesh.stride:
        raise ReadError(f"mesh {mesh.name!r}: vertex format is wider than the mesh stride {mesh.stride}")
    raw = np.frombuffer(mesh.vertices, dtype=np.uint8, count=v * mesh.stride).reshape(v, mesh.stride)
    positions: F32 | None = None
    dirs: dict[str, F32] = {}
    uvs: list[F32] = []
    colors: list[F32] = []
    joints: npt.NDArray[np.uint8] | None = None
    weights: F32 | None = None
    extra: dict[str, npt.NDArray[np.uint8]] = {}
    offset = 0
    for i, (ve, el) in enumerate(zip(fmt.elements, mesh.elements, strict=True)):
        block = np.ascontiguousarray(raw[:, offset : offset + ve.size])
        offset += ve.size
        packed = el.type == 5
        floaty = el.type in (6, 7)
        data: npt.NDArray[np.generic] | None = None
        if not packed and el.type in _DTYPES:
            data = block.view(_DTYPES[el.type]).reshape(v, el.count)
        used = True
        if ve.usage == "P" and positions is None and data is not None and floaty and el.count >= 3:
            positions = data[:, :3].astype(np.float32)
        elif ve.usage in "NGB" and ve.usage not in dirs and (packed or (data is not None and floaty and el.count >= 3)):
            if packed:
                d = block[:, :3].astype(np.float32) / 127.5 - 1.0
            else:
                assert data is not None
                d = data[:, :3].astype(np.float32)
            if ve.usage != "N":  # tangent/bitangent are stored negated (T = -dP/du, B = -dP/dv)
                d = -d
            dirs[ve.usage] = _unit(d)
        elif ve.usage == "T" and data is not None and floaty and el.count >= 2:
            uv = data[:, :2].astype(np.float32)
            uv[:, 1] = 1.0 - uv[:, 1]
            uvs.append(uv)
        elif ve.usage == "C" and len(colors) < 2 and (packed or (data is not None and floaty)):
            if packed:
                colors.append(block.astype(np.float32) / 255.0)
            else:
                assert data is not None
                colors.append(data.astype(np.float32).reshape(v, el.count))
        elif ve.usage == "I" and packed and joints is None:
            joints = block.copy()
        elif ve.usage == "W" and packed and weights is None:
            weights = block.astype(np.float32) / 255.0
        else:
            used = False
        if not used:
            extra[f"{ve.code}_{i}"] = block.copy()
    if positions is None:
        raise ReadError(f"mesh {mesh.name!r} has no positions")
    bpv = mesh.bones_per_vertex
    if joints is not None:
        n = max(1, min(4, bpv or (4 if weights is not None else 1)))
        if weights is None or n == 1:
            weights = np.zeros((v, 4), np.float32)
            weights[:, 0] = 1.0
        elif n < 4:
            weights = weights.copy()
            weights[:, n:] = 0.0
    else:
        weights = None
    n_idx = len(mesh.indices)
    idx = np.asarray(mesh.indices, dtype=np.int32)
    if n_idx % 3:
        raise ReadError(f"mesh {mesh.name!r}: index count {n_idx} is not a multiple of 3")
    if n_idx and int(idx.max()) >= v:
        raise ReadError(f"mesh {mesh.name!r}: index out of range")
    subs = [Submesh(s.first_index, s.index_count, s.material) for s in mesh.submeshes]
    if any(s.first_corner < 0 or s.corner_count < 0 or s.first_corner + s.corner_count > n_idx for s in subs):
        raise ReadError(f"mesh {mesh.name!r}: submesh range exceeds index count {n_idx}")
    if not subs and n_idx:
        subs = [Submesh(0, n_idx, 0)]
    n_b = directions_to_blender(dirs["N"]) if "N" in dirs else None
    t_b = directions_to_blender(dirs["G"]) if "G" in dirs else None
    signs = None
    if n_b is not None and t_b is not None and "B" in dirs:
        # Blender UV v' = 1 - v flips dP/dv, so compare cross(N, T) with -B.
        b_b = -directions_to_blender(dirs["B"])
        signs = np.where(np.einsum("ij,ij->i", np.cross(n_b, t_b), b_b) < 0.0, -1.0, 1.0).astype(np.float32)
    arrays = MeshArrays(
        positions=positions_to_blender(positions),
        corner_vertex=np.asarray(flip_winding(idx), dtype=np.int32),
        normals=n_b,
        tangents=t_b,
        bitangent_signs=signs,
        uvs=uvs,
        colors=colors,
        joint_indices=joints,
        joint_weights=weights,
        submeshes=subs,
        extra=extra,
    )
    return RdmMesh(arrays, fmt, mesh.skeleton, bpv)


def read_rdm_meshes(data: bytes) -> RdmContent:
    """Decode every mesh and skeleton of an rdm into Blender space (raises ``ReadError`` on bad files)."""
    try:
        rdm = read_rdm(data)
    except CRdmReadError as exc:
        raise ReadError(f"cannot read rdm: {exc}") from exc
    meshes = [_decode_mesh(m) for m in rdm.meshes]
    skeletons = [_decode_skeleton(s) for s in rdm.skeletons]
    for m in meshes:
        if m.skeleton_index is not None and m.skeleton_index >= len(skeletons):
            log.warning("mesh names skeleton %d of %d", m.skeleton_index, len(skeletons))
        elif m.skeleton_index is not None and m.arrays.joint_indices is not None and m.arrays.joint_indices.size:
            count = len(skeletons[m.skeleton_index].joints)
            ji = m.arrays.joint_indices
            if count and int(ji.max()) >= count:
                log.warning("mesh joint index %d >= joint count %d", int(ji.max()), count)
    return RdmContent(meshes, skeletons, len(rdm.materials), rdm)


def _keys(data: bytes, block: SKeyBlock, big_endian: bool) -> npt.NDArray[np.float64]:
    """A key block as ``(n, 8)`` float64 rows (rotation x y z w, position x y z, time), sorted by time (stable)."""
    f32 = np.dtype(">f4" if big_endian else "<f4")
    if block.item_size >= KEYFRAME:  # every shipped file: 0x20-byte items, read in place
        items = np.ndarray((block.count, 8), f32, buffer=data, offset=block.offset, strides=(block.item_size, 4))
    else:  # shorter items are zero-filled, as the vendor reader does
        raw = np.ndarray(
            (block.count, block.item_size), np.uint8, buffer=data, offset=block.offset, strides=(block.item_size, 1)
        )
        padded = np.zeros((block.count, KEYFRAME), np.uint8)
        padded[:, : block.item_size] = raw
        items = padded.view(f32)
    with np.errstate(invalid="ignore"):  # signalling NaNs become quiet, as float() of the vendor floats does
        keys = items.astype(np.float64)
    times = keys[:, 7]
    if np.isnan(times).any():  # NaN breaks argsort's order; sort exactly as sorted() would
        order = np.asarray(sorted(range(len(times)), key=times.tolist().__getitem__), dtype=np.intp)
    else:
        order = np.argsort(times, kind="stable")
    return keys[order]


def read_rdm_animations(data: bytes) -> list[AnimationClip]:
    """Decode every animation of an rdm into Blender space (raises ``ReadError`` on bad files)."""
    data = bytes(data)
    try:
        rdm = read_rdm_key_blocks(data)
    except CRdmReadError as exc:
        raise ReadError(f"cannot read rdm: {exc}") from exc
    clips = []
    for anim in rdm.animations:
        tracks = []
        for track in anim.tracks:
            keys = _keys(data, track.keys, rdm.big_endian)  # type: ignore[arg-type]
            # stored as the conjugate: un-conjugate (-x, -y, -z, w), then M R M^-1 (-x, -z, -y, w): (x, z, y, w)
            rotations = keys[:, [0, 2, 1, 3]]
            positions = positions_to_blender(keys[:, 4:7]).astype(np.float64)
            tracks.append((track.joint, np.ascontiguousarray(keys[:, 7]), rotations, positions))
        clips.append(AnimationClip(anim.name, max(anim.duration_ms, 0) / 1000.0, int(anim.frame_rate), tuple(tracks)))
    return clips


@functools.lru_cache(maxsize=16)
def read_rdm_animations_cached(data: bytes) -> tuple[AnimationClip, ...]:
    """``read_rdm_animations`` memoised on the file bytes (measuring and loading a clip decode it once). Read-only."""
    return tuple(read_rdm_animations(data))
