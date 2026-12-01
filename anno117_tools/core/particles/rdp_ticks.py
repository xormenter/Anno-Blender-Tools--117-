"""RdpTicks: the dequantised per-tick tracks of an ``.rdp`` (design note 17 §2.5), vectorised, in Anno space."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from ..errors import ReadError
from .rdp_file import RdpFile

F32 = npt.NDArray[np.float32]
I32 = npt.NDArray[np.int32]
_I16_MAX = 32767.0
_U8_MAX = 255.0


def _track(rdp: RdpFile, tag: str, dtype: str, width: int, ticks: int) -> F32:
    data = rdp.blob(tag)
    if len(data) < ticks * width * np.dtype(dtype).itemsize:
        raise ReadError(f"rdp: track {tag} is shorter than {ticks} ticks")
    return np.frombuffer(data, dtype=dtype, count=ticks * width).reshape(ticks, width).astype(np.float32)


@dataclass(frozen=True, slots=True, eq=False)
class RdpTicks:
    """One row per live particle-frame, particle-major.

    ``frame`` is wrapped into ``[0, FrameCount)``; ``rotation`` is the raw byte triple / 255 (encoding open, 17 §5);
    ``color`` is RGBA in 0..1 as stored; ``age`` counts frames since the particle's birth, ``life`` is its frame count
    (flipbooks animate over the particle's life, 17 §2.3).
    """

    particle: I32
    frame: I32
    material: I32
    position: F32
    rotation: F32
    scale: F32
    color: F32
    age: I32
    life: I32

    def __len__(self) -> int:
        return len(self.frame)

    @staticmethod
    def decode(rdp: RdpFile) -> RdpTicks:
        starts, counts = rdp.spans()
        ticks = int(counts.sum())
        if ticks != rdp.tick_count:
            raise ReadError(f"rdp: {ticks} ticks from the spans, TotalTickCount says {rdp.tick_count}")
        particle = np.repeat(np.arange(len(counts), dtype=np.int32), counts)
        first = np.repeat(np.cumsum(counts) - counts, counts)  # tick index where each tick's particle begins
        age = np.arange(ticks) - first
        frame = (np.repeat(starts, counts) + age) % rdp.frame_count
        materials = np.frombuffer(rdp.blob("P_Materials"), dtype=np.uint8, count=len(counts))
        quantised = _track(rdp, "T_Positions", "<i2", 3, ticks)  # signed: 0 is the box centre
        center = np.asarray(rdp.center, dtype=np.float32)
        extents = np.asarray(rdp.extents, dtype=np.float32)
        position = center + quantised / _I16_MAX * extents
        return RdpTicks(
            particle=particle,
            frame=frame.astype(np.int32),
            material=materials[particle].astype(np.int32),
            position=position.astype(np.float32),
            rotation=(_track(rdp, "T_Rotations", "u1", 3, ticks) / _U8_MAX).astype(np.float32),
            scale=(_track(rdp, "T_Scales", "u1", 3, ticks) * (rdp.max_scale / _U8_MAX)).astype(np.float32),
            color=(_track(rdp, "T_Colors", "u1", 4, ticks) / _U8_MAX).astype(np.float32),
            age=age.astype(np.int32),
            life=np.repeat(counts, counts).astype(np.int32),
        )
