"""Blender image -> numpy pixels, channel packing (G6) and content hash."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from numpy.typing import NDArray

from ...core.errors import AnnoError
from ...core.infra.content_hash import hash_arrays

if TYPE_CHECKING:
    import bpy

PACK_ROLES = ("normal", "metal")


def image_to_rgba(image: bpy.types.Image) -> NDArray[np.float32]:
    """Pixels of ``image`` as a top-down ``(H, W, 4)`` float32 array (Blender stores bottom-up)."""
    width, height = int(image.size[0]), int(image.size[1])
    if width <= 0 or height <= 0:
        raise AnnoError(f"image {image.name} has no pixels", path=image.name)
    flat = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(flat)
    return np.ascontiguousarray(flat.reshape(height, width, 4)[::-1])


def _fit(plane: NDArray[np.float32], height: int, width: int) -> NDArray[np.float32]:
    """Nearest-neighbour resize of a 2D plane to (height, width)."""
    if plane.shape == (height, width):
        return plane
    rows = (np.arange(height) * plane.shape[0] // height).astype(np.intp)
    cols = (np.arange(width) * plane.shape[1] // width).astype(np.intp)
    return np.ascontiguousarray(plane[rows][:, cols])


def _gray(image: bpy.types.Image | None, height: int, width: int, default: float) -> NDArray[np.float32]:
    if image is None:
        return np.full((height, width), default, dtype=np.float32)
    return _fit(image_to_rgba(image)[..., 0], height, width)


def pack_channels(slots: dict[str, bpy.types.Image | None], role: str) -> NDArray[np.float32]:
    """Pack separate images into the game texture layout (G6).

    ``normal``: RG from slot ``normal``, B from slot ``glow`` (default 0), A from slot ``gloss`` (default 0).
    ``metal``: R from slot ``metal`` (default 0), G and B 0, A from slot ``ao`` (default 1).
    Extra slot images contribute their red channel and are resized to the main image.
    Other roles: the slot ``main`` is returned unchanged.
    """
    main_key = role if role in PACK_ROLES else "main"
    main = slots.get(main_key)
    if main is None:
        raise AnnoError(f"no {main_key} image to pack for role {role}")
    base = image_to_rgba(main)
    if role not in PACK_ROLES:
        return base
    height, width = base.shape[:2]
    out = np.zeros_like(base)
    out[..., 0] = base[..., 0]
    if role == "normal":
        out[..., 1] = base[..., 1]
        out[..., 2] = _gray(slots.get("glow"), height, width, 0.0)
        out[..., 3] = _gray(slots.get("gloss"), height, width, 0.0)
    else:
        out[..., 3] = _gray(slots.get("ao"), height, width, 1.0)
    return out


def image_hash(image: bpy.types.Image) -> str:
    """Content hash of the 8-bit quantised pixels plus size."""
    return rgba_hash(image_to_rgba(image))


def rgba_hash(rgba: NDArray[np.float32]) -> str:
    """Content hash of already read (or packed) pixels; covers every packed slot image."""
    quantised = np.rint(np.clip(rgba, 0.0, 1.0) * 255.0).astype(np.uint8)
    return hash_arrays(quantised)
