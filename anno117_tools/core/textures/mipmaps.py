"""Mip chain generation (box filter)."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

_F32 = NDArray[np.float32]


def _to_float(rgba: NDArray[np.generic]) -> _F32:
    if rgba.ndim != 3 or rgba.shape[2] != 4:
        raise ValueError("expected an (H, W, 4) array")
    if rgba.dtype == np.uint8:
        return (rgba.astype(np.float32) / 255.0).astype(np.float32)
    return np.clip(rgba.astype(np.float32), 0.0, 1.0)


def _srgb_to_linear(c: _F32) -> _F32:
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


def _linear_to_srgb(c: _F32) -> _F32:
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055).astype(np.float32)


def _halve(a: _F32) -> _F32:
    h, w = a.shape[:2]
    if w > 1:
        if w % 2:
            a = np.concatenate([a, a[:, -1:]], axis=1)
        a = ((a[:, 0::2] + a[:, 1::2]) * 0.5)[:, : max(1, w // 2)]
    if h > 1:
        if h % 2:
            a = np.concatenate([a, a[-1:]], axis=0)
        a = ((a[0::2] + a[1::2]) * 0.5)[: max(1, h // 2)]
    return a.astype(np.float32)


def build_mips(rgba: NDArray[np.generic], srgb: bool) -> list[NDArray[np.float32]]:
    """Full mip chain down to 1x1 as float32 0..1 arrays, level 0 first.

    With ``srgb`` the colour channels are averaged in linear light (alpha stays linear).
    Level sizes are floor(size / 2) like Direct3D; odd sizes replicate the last row/column while averaging.
    """
    cur = _to_float(rgba)
    if srgb:
        cur[..., :3] = _srgb_to_linear(cur[..., :3])
    out: list[_F32] = []
    while True:
        level = cur.copy()
        if srgb:
            level[..., :3] = _linear_to_srgb(level[..., :3])
        out.append(level)
        if cur.shape[0] == 1 and cur.shape[1] == 1:
            break
        cur = _halve(cur)
    return out
