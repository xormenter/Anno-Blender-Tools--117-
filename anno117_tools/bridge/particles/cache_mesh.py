"""The point-cloud cache of an ``.rdp`` (design note 17 §3.1): one vertex per tick, tracks as attributes.

Shared by every PARTICLE that plays the same file; filled with ``foreach_set`` only (no per-tick Python).
"""

from __future__ import annotations

import bpy
import numpy as np

from ...core.domain.data_path import DataPath
from ...core.geometry.coordinate_system import positions_to_blender
from ...core.particles.rdp_file import RdpFile
from ...core.particles.rdp_ticks import RdpTicks

PATH_KEY = "anno117_rdp_path"
FRAME_COUNT_KEY = "anno117_rdp_frame_count"
FRAME_TIME_KEY = "anno117_rdp_frame_time"
LOOPED_KEY = "anno117_rdp_looped"
FRAME = "anno_frame"
MATERIAL = "anno_mat"
ROTATION = "anno_rot"
SCALE = "anno_scale"
COLOR = "anno_color"
BILLBOARD = "anno_billboard"
AGE = "anno_age"  # 0..1 over the particle's life
AGE_SECONDS = "anno_age_s"


def find_cache_mesh(path: DataPath) -> bpy.types.Mesh | None:
    for mesh in bpy.data.meshes:
        stored = mesh.get(PATH_KEY)
        if isinstance(stored, str) and DataPath.of(stored) == path:
            return mesh
    return None


def _attribute(mesh: bpy.types.Mesh, name: str, kind: str, values: np.ndarray, key: str) -> None:
    attribute = mesh.attributes.new(name, kind, "POINT")
    attribute.data.foreach_set(key, np.ascontiguousarray(values).ravel())


def build_cache_mesh(path: DataPath, rdp: RdpFile) -> bpy.types.Mesh:
    """A new mesh of the decoded ticks of ``rdp``; materials are appended by the caller in material order."""
    ticks = RdpTicks.decode(rdp)
    billboard_of = np.array([m.view_aligned != 0 for m in rdp.materials()] or [True], dtype=bool)
    material = np.clip(ticks.material, 0, len(billboard_of) - 1)
    mesh = bpy.data.meshes.new(f"RDP:{path.stem}")
    mesh.vertices.add(len(ticks))
    mesh.vertices.foreach_set("co", positions_to_blender(ticks.position).ravel())
    _attribute(mesh, FRAME, "INT", ticks.frame, "value")
    _attribute(mesh, MATERIAL, "INT", material, "value")
    _attribute(mesh, ROTATION, "FLOAT_VECTOR", ticks.rotation, "vector")
    _attribute(mesh, SCALE, "FLOAT_VECTOR", ticks.scale, "vector")
    _attribute(mesh, COLOR, "FLOAT_COLOR", ticks.color, "color")
    _attribute(mesh, BILLBOARD, "BOOLEAN", billboard_of[material], "value")
    _attribute(mesh, AGE, "FLOAT", ticks.age / np.maximum(ticks.life - 1, 1), "value")
    _attribute(mesh, AGE_SECONDS, "FLOAT", ticks.age * (rdp.frame_time_ms / 1000.0), "value")
    mesh[PATH_KEY] = path.key
    mesh[FRAME_COUNT_KEY] = rdp.frame_count
    mesh[FRAME_TIME_KEY] = rdp.frame_time_ms
    mesh[LOOPED_KEY] = rdp.looped
    mesh.update()
    return mesh
