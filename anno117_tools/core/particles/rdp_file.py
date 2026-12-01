"""RdpFile: typed read access to a parsed ``.rdp`` (design note 17 §2.2-2.5); the nodes stay the source of truth."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from ..errors import ReadError
from .rdp_codec import read_rdp, write_rdp
from .rdp_material import RdpMaterial
from .rdp_node import RdpNode

Vec3 = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class RdpFile:
    nodes: tuple[RdpNode, ...]

    @staticmethod
    def read(data: bytes) -> RdpFile:
        return RdpFile(read_rdp(data))

    def write(self) -> bytes:
        return write_rdp(self.nodes)

    def node(self, tag: str) -> RdpNode | None:
        return next((n for n in self.nodes if n.tag == tag), None)

    def number(self, tag: str, default: float = 0.0) -> float:
        node = self.node(tag)
        if node is None or node.text is None:
            return default
        try:
            return float(node.text)
        except ValueError:
            return default

    def vector(self, tag: str) -> Vec3:
        node = self.node(tag)
        if node is None:
            return (0.0, 0.0, 0.0)
        values = []
        for axis in ("x", "y", "z"):
            child = node.child(axis)
            values.append(float(child.text) if child is not None and child.text else 0.0)
        return (values[0], values[1], values[2])

    def blob(self, tag: str) -> bytes:
        node = self.node(tag)
        if node is None or node.data is None:
            raise ReadError(f"rdp: blob {tag} missing")
        return node.data

    @property
    def frame_count(self) -> int:
        return max(int(self.number("FrameCount", 1.0)), 1)

    @property
    def frame_time_ms(self) -> float:
        value = self.number("FrameTime", 1000.0 / 30.0)
        return value if value > 0.0 else 1000.0 / 30.0

    @property
    def looped(self) -> bool:
        return self.number("Looped") != 0.0

    @property
    def particle_count(self) -> int:
        return int(self.number("ParticleCount"))

    @property
    def tick_count(self) -> int:
        return int(self.number("TotalTickCount"))

    @property
    def max_scale(self) -> float:
        return self.number("MaxScale", 1.0)

    @property
    def center(self) -> Vec3:
        return self.vector("Center")

    @property
    def extents(self) -> Vec3:
        return self.vector("Extents")

    @property
    def duration_s(self) -> float:
        return self.frame_count * self.frame_time_ms / 1000.0

    def materials(self) -> tuple[RdpMaterial, ...]:
        box = self.node("Materials")
        texture_node = self.node("TexturePath")
        fallback = texture_node.text.strip() if texture_node is not None and texture_node.text else ""
        if box is None:
            return ()
        return tuple(RdpMaterial.of(m, fallback) for m in box.children if m.tag == "Material")

    def spans(self) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int64]]:
        """(start frame, tick count) per particle. Looped particles may wrap past the last frame (17 §2.4)."""
        n = self.particle_count
        starts = np.frombuffer(self.blob("P_Starts"), dtype="<u2", count=n).astype(np.int64)
        ends = np.frombuffer(self.blob("P_Ends"), dtype="<u2", count=n).astype(np.int64)
        return starts, (ends - starts) % self.frame_count + 1
