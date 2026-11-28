"""Quantisation and packing rules of rdm vertex elements (the inverse of ``rdm_mesh_reader``).

Shared by the vertex welder (which merges corners that quantise to the same bytes) and the rdm writer.
Kind letters are those of ``vertex_format``: ``h`` half, ``f`` float, ``b`` packed bytes, ``c`` cloth bytes.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

F32 = npt.NDArray[np.float32]
U8 = npt.NDArray[np.uint8]


def pack_directions(d: F32) -> U8:
    """Unit vectors ``(N, 3)`` -> packed ``(N, 4)`` bytes, ``round((c + 1) * 127.5)``, 4th byte 0."""
    out = np.zeros((d.shape[0], 4), np.uint8)
    out[:, :3] = np.clip(np.rint((d.astype(np.float64) + 1.0) * 127.5), 0, 255).astype(np.uint8)
    return out


def quantize_directions(d: F32, kind: str) -> F32:
    """What a direction reads back as after being stored in a ``kind`` element."""
    if kind in "bc":
        return (pack_directions(d)[:, :3].astype(np.float32) / 127.5 - 1.0).astype(np.float32)
    if kind == "h":
        return d.astype(np.float16).astype(np.float32)
    return d.astype(np.float32)


def quantize_floats(x: F32, kind: str) -> F32:
    """Positions and UVs: half elements round to float16."""
    if kind == "h":
        return x.astype(np.float16).astype(np.float32)
    return x.astype(np.float32)


def pack_unorm(x: F32) -> U8:
    """0..1 values -> bytes ``round(x * 255)``."""
    return np.clip(np.rint(x.astype(np.float64) * 255.0), 0, 255).astype(np.uint8)


def quantize_unorm(x: F32, kind: str) -> F32:
    """Colours and weights: byte elements store ``/255``, half elements round to float16."""
    if kind in "bc":
        return (pack_unorm(x).astype(np.float32) / 255.0).astype(np.float32)
    if kind == "h":
        return x.astype(np.float16).astype(np.float32)
    return x.astype(np.float32)


def as_bytes(block: npt.NDArray[np.generic], kind: str) -> U8:
    """A decoded ``(V, k)`` column as little-endian bytes ``(V, size)`` of a ``kind`` element."""
    if kind == "h":
        return np.ascontiguousarray(block.astype("<f2")).view(np.uint8).reshape(block.shape[0], -1)
    if kind == "f":
        return np.ascontiguousarray(block.astype("<f4")).view(np.uint8).reshape(block.shape[0], -1)
    return np.ascontiguousarray(block, dtype=np.uint8).reshape(block.shape[0], -1)
