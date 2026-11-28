"""Which DXGI format a texture role gets, and the job description for the encode worker."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from .dds_writer import DxgiFormat

_BC7_ROLES = frozenset({"diffuse", "normal", "metal"})
_BC1_ROLES = frozenset({"night_glow", "dye_mask"})
_SRGB_ROLES = frozenset({"diffuse"})
TINY_SIDE = 16


def format_for_role(role: str, width: int, height: int) -> DxgiFormat:
    """Format per role (G5): diffuse/normal/metal BC7, height BC4, night glow and dye mask BC1.

    Tiny dye strips (a side of at most 16 px) and unknown roles are stored as RGBA8.
    """
    if role == "dye_mask" and min(width, height) <= TINY_SIDE:
        return DxgiFormat.R8G8B8A8_UNORM
    if role in _BC7_ROLES:
        return DxgiFormat.BC7_UNORM
    if role == "height":
        return DxgiFormat.BC4_UNORM
    if role in _BC1_ROLES:
        return DxgiFormat.BC1_UNORM
    return DxgiFormat.R8G8B8A8_UNORM


def role_is_srgb(role: str) -> bool:
    """True when mips of this role are averaged in linear light."""
    return role in _SRGB_ROLES


@dataclass(frozen=True, slots=True)
class TextureJob:
    """One texture to encode.

    ``target`` is the path without quality suffix and extension: quality level q is written to
    ``<target>_<q>.dds`` and downscaled by 2**q. Pixels come from ``rgba`` or from a ``.npy`` file
    (``source_npy``, so the job stays small when sent to a worker process).
    """

    role: str
    target: Path
    rgba: NDArray[np.generic] | None = None
    source_npy: Path | None = None
    quality_levels: tuple[int, ...] = (0,)
    backend: str = "ETCPAK"

    def target_for(self, quality: int) -> Path:
        """Output file of a quality level."""
        return self.target.with_name(f"{self.target.name}_{quality}.dds")
