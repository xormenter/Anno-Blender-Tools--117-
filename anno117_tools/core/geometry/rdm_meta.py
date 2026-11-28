"""Everything of a source rdm that the mesh arrays do not carry, so unedited parts are written back unchanged."""

from __future__ import annotations

import json
from dataclasses import dataclass

from ..errors import ReadError
from .rdm_mesh_reader import RdmContent

Vec3 = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class JointMeta:
    """One skeleton joint exactly as stored in the rdm."""

    name: str
    position: Vec3
    rotation: tuple[float, float, float, float]
    parent: int | None
    box_min: Vec3
    box_max: Vec3


@dataclass(frozen=True, slots=True)
class SkeletonMeta:
    """One skeleton exactly as stored in the rdm."""

    word: int
    extra: bytes
    joints: tuple[JointMeta, ...]


@dataclass(frozen=True, slots=True)
class RdmMeta:
    """Header, export info, material records and skeletons of an rdm (JSON-able, bytes as hex).

    Defaults describe a new file: the vendored writer's export strings and 117's 0x34 header.
    """

    header1_size: int = 0x34
    export_path: str | None = None
    header1_floats: tuple[float, ...] | None = None
    source: str = "anno-toolbox"
    exporter: str = "cloth.rmp"
    mesh_name: str = "mesh"
    material_names: tuple[str, ...] = ()
    material_textures: tuple[str, ...] = ()
    material_words: tuple[int, ...] = ()
    skeleton_index: int | None = None
    bones_per_vertex: int | None = None
    skeletons: tuple[SkeletonMeta, ...] = ()

    @staticmethod
    def from_content(content: RdmContent, mesh_index: int = 0) -> RdmMeta:
        """Collect the meta data of mesh ``mesh_index`` of a decoded rdm."""
        src = content.source
        if not 0 <= mesh_index < len(content.meshes):
            raise ReadError(f"rdm has no mesh {mesh_index}")
        mesh = content.meshes[mesh_index]
        skeletons = tuple(
            SkeletonMeta(
                sk.word,
                bytes(sk.extra),
                tuple(
                    JointMeta(
                        j.name,
                        (j.position[0], j.position[1], j.position[2]),
                        (j.rotation[0], j.rotation[1], j.rotation[2], j.rotation[3]),
                        j.parent,
                        (j.box_min[0], j.box_min[1], j.box_min[2]),
                        (j.box_max[0], j.box_max[1], j.box_max[2]),
                    )
                    for j in sk.joints
                ),
            )
            for sk in src.skeletons
        )
        return RdmMeta(
            header1_size=src.header1_size,
            export_path=src.export_path,
            header1_floats=None if src.header1_floats is None else tuple(src.header1_floats),
            source=src.source,
            exporter=src.exporter,
            mesh_name=src.meshes[mesh_index].name,
            material_names=tuple(m.name for m in src.materials),
            material_textures=tuple(m.texture for m in src.materials),
            material_words=tuple(m.word8 for m in src.materials),
            skeleton_index=mesh.skeleton_index,
            bones_per_vertex=mesh.bones_per_vertex,
            skeletons=skeletons,
        )

    def to_json(self) -> str:
        """Serialise to JSON text (skeleton ``extra`` bytes as hex)."""
        d = {
            "header1_size": self.header1_size,
            "export_path": self.export_path,
            "header1_floats": None if self.header1_floats is None else list(self.header1_floats),
            "source": self.source,
            "exporter": self.exporter,
            "mesh_name": self.mesh_name,
            "material_names": list(self.material_names),
            "material_textures": list(self.material_textures),
            "material_words": list(self.material_words),
            "skeleton_index": self.skeleton_index,
            "bones_per_vertex": self.bones_per_vertex,
            "skeletons": [
                {
                    "word": s.word,
                    "extra": s.extra.hex(),
                    "joints": [
                        [j.name, list(j.position), list(j.rotation), j.parent, list(j.box_min), list(j.box_max)]
                        for j in s.joints
                    ],
                }
                for s in self.skeletons
            ],
        }
        return json.dumps(d, separators=(",", ":"))

    @staticmethod
    def from_json(text: str) -> RdmMeta:
        """Inverse of ``to_json``; malformed text raises ``ReadError``."""
        try:
            d = json.loads(text)
            floats = d["header1_floats"]
            return RdmMeta(
                header1_size=int(d["header1_size"]),
                export_path=d["export_path"],
                header1_floats=None if floats is None else tuple(float(x) for x in floats),
                source=d["source"],
                exporter=d["exporter"],
                mesh_name=d["mesh_name"],
                material_names=tuple(d["material_names"]),
                material_textures=tuple(d["material_textures"]),
                material_words=tuple(int(x) for x in d["material_words"]),
                skeleton_index=d["skeleton_index"],
                bones_per_vertex=d["bones_per_vertex"],
                skeletons=tuple(
                    SkeletonMeta(
                        int(s["word"]),
                        bytes.fromhex(s["extra"]),
                        tuple(
                            JointMeta(
                                str(j[0]),
                                (float(j[1][0]), float(j[1][1]), float(j[1][2])),
                                (float(j[2][0]), float(j[2][1]), float(j[2][2]), float(j[2][3])),
                                None if j[3] is None else int(j[3]),
                                (float(j[4][0]), float(j[4][1]), float(j[4][2])),
                                (float(j[5][0]), float(j[5][1]), float(j[5][2])),
                            )
                            for j in s["joints"]
                        ),
                    )
                    for s in d["skeletons"]
                ),
            )
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            raise ReadError(f"invalid rdm meta: {exc}") from exc
