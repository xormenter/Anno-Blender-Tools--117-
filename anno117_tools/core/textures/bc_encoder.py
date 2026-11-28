"""Block compression of one mip level: etcpak (BC1/4/5/7), numpy (BC1/BC4/BC5), texconv (optional).

etcpak is the only third-party import of ``core`` and is imported lazily.
"""

from __future__ import annotations

import importlib
import logging
from enum import Enum
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ..errors import UnsupportedError
from .dds_writer import DxgiFormat
from .texconv_backend import encode_texconv, find_texconv

log = logging.getLogger(__name__)


class EncoderBackend(str, Enum):
    """Available block compressors."""

    ETCPAK = "ETCPAK"
    NUMPY = "NUMPY"
    TEXCONV = "TEXCONV"


def _load_etcpak() -> Any | None:
    try:
        return importlib.import_module("etcpak")
    except ImportError:
        return None


def available_backends(texconv_path: str | None = None) -> tuple[EncoderBackend, ...]:
    """Backends usable right now (NUMPY always)."""
    out: list[EncoderBackend] = []
    if _load_etcpak() is not None:
        out.append(EncoderBackend.ETCPAK)
    out.append(EncoderBackend.NUMPY)
    if find_texconv(texconv_path) is not None:
        out.append(EncoderBackend.TEXCONV)
    return tuple(out)


def _to_u8(rgba: NDArray[Any]) -> NDArray[np.uint8]:
    if rgba.ndim != 3 or rgba.shape[2] != 4:
        raise ValueError("expected an (H, W, 4) array")
    if rgba.dtype == np.uint8:
        return np.asarray(rgba, dtype=np.uint8)
    scaled: NDArray[np.uint8] = np.rint(np.clip(rgba.astype(np.float32), 0.0, 1.0) * 255.0).astype(np.uint8)
    return scaled


def _pad4(a: NDArray[Any]) -> NDArray[Any]:
    h, w = a.shape[:2]
    ph, pw = (-h) % 4, (-w) % 4
    if ph or pw:
        a = np.pad(a, ((0, ph), (0, pw)) + ((0, 0),) * (a.ndim - 2), mode="edge")
    return a


def _blocks(a: NDArray[Any]) -> NDArray[Any]:
    """(H, W, C) -> (N, 16, C): blocks row-major, pixels row-major inside a block."""
    a = _pad4(a)
    h, w, c = a.shape
    blocks: NDArray[Any] = a.reshape(h // 4, 4, w // 4, 4, c).transpose(0, 2, 1, 3, 4).reshape(-1, 16, c)
    return blocks


def _bc4_blocks(ch: NDArray[Any]) -> NDArray[np.uint8]:
    """ch: (N, 16) uint8 -> (N, 8) BC4 blocks (8-value mode, min/max endpoints)."""
    v = ch.astype(np.int32)
    hi = v.max(axis=1)
    lo = v.min(axis=1)
    n = v.shape[0]
    pal = np.zeros((n, 8), np.int32)
    pal[:, 0], pal[:, 1] = hi, lo
    for i in range(1, 7):
        pal[:, 1 + i] = ((7 - i) * hi + i * lo + 3) // 7
    idx = np.abs(v[:, :, None] - pal[:, None, :]).argmin(axis=2).astype(np.uint64)
    bits = np.zeros(n, np.uint64)
    for p in range(16):
        bits |= idx[:, p] << np.uint64(3 * p)
    out = np.zeros((n, 8), np.uint8)
    out[:, 0], out[:, 1] = hi, lo
    for k in range(6):
        out[:, 2 + k] = ((bits >> np.uint64(8 * k)) & np.uint64(0xFF)).astype(np.uint8)
    return out


def _expand565(c: NDArray[Any]) -> NDArray[Any]:
    r, g, b = (c >> 11) & 31, (c >> 5) & 63, c & 31
    return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], axis=-1)


def _q565(c: NDArray[Any]) -> NDArray[Any]:
    r = (c[:, 0] * 31 + 127) // 255
    g = (c[:, 1] * 63 + 127) // 255
    b = (c[:, 2] * 31 + 127) // 255
    packed: NDArray[Any] = ((r << 11) | (g << 5) | b).astype(np.int32)
    return packed


def _bc1_blocks(rgb: NDArray[Any]) -> NDArray[np.uint8]:
    """rgb: (N, 16, 3) -> (N, 8) BC1 blocks (4-colour mode, inset bounding-box endpoint fit)."""
    v = rgb.astype(np.int32)
    n = v.shape[0]
    lo, hi = v.min(axis=1), v.max(axis=1)
    inset = (hi - lo) >> 4
    lo, hi = lo + inset, hi - inset
    c0, c1 = _q565(hi), _q565(lo)
    swap = c0 < c1
    c0, c1 = np.where(swap, c1, c0), np.where(swap, c0, c1)
    p0, p1 = _expand565(c0), _expand565(c1)
    pal = np.stack([p0, p1, (2 * p0 + p1) // 3, (p0 + 2 * p1) // 3], axis=1)
    dist = ((v[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(axis=3)
    idx = dist.argmin(axis=2).astype(np.uint32)
    idx[c0 == c1] = 0  # c0 == c1 would select 3-colour mode; keep a single colour
    bits = np.zeros(n, np.uint32)
    for p in range(16):
        bits |= idx[:, p] << np.uint32(2 * p)
    out = np.zeros((n, 8), np.uint8)
    out[:, 0], out[:, 1] = c0 & 0xFF, c0 >> 8
    out[:, 2], out[:, 3] = c1 & 0xFF, c1 >> 8
    for k in range(4):
        out[:, 4 + k] = ((bits >> np.uint32(8 * k)) & np.uint32(0xFF)).astype(np.uint8)
    return out


def _encode_numpy(a: NDArray[np.uint8], fmt: DxgiFormat) -> bytes:
    if fmt == DxgiFormat.BC1_UNORM:
        return _bc1_blocks(_blocks(a[..., :3])).tobytes()
    if fmt == DxgiFormat.BC4_UNORM:
        return _bc4_blocks(_blocks(a[..., :1])[:, :, 0]).tobytes()
    if fmt == DxgiFormat.BC5_UNORM:
        b = _blocks(a[..., :2])
        return np.concatenate([_bc4_blocks(b[:, :, 0]), _bc4_blocks(b[:, :, 1])], axis=1).tobytes()
    raise UnsupportedError(f"numpy backend cannot encode {fmt.name}")


def _encode_etcpak(a: NDArray[np.uint8], fmt: DxgiFormat) -> bytes:
    etc = _load_etcpak()
    if etc is None:
        raise UnsupportedError("etcpak is not installed")
    h, w = a.shape[:2]
    data = np.ascontiguousarray(_pad4(a)).tobytes()
    ph, pw = ((h + 3) // 4) * 4, ((w + 3) // 4) * 4
    fn = {
        DxgiFormat.BC1_UNORM: etc.compress_bc1,
        DxgiFormat.BC4_UNORM: etc.compress_bc4,
        DxgiFormat.BC5_UNORM: etc.compress_bc5,
        DxgiFormat.BC7_UNORM: etc.compress_bc7,
    }.get(fmt)
    if fn is None:
        raise UnsupportedError(f"etcpak backend cannot encode {fmt.name}")
    return bytes(fn(data, pw, ph))


def encode(rgba: NDArray[Any], fmt: DxgiFormat, backend: EncoderBackend) -> bytes:
    """Encode one mip level (H, W, 4; uint8 or float32 0..1) to the raw data of ``fmt``.

    Edges are padded to whole 4x4 blocks by clamping. Raises ``UnsupportedError`` when the backend
    cannot produce the format or is not available.
    """
    if fmt == DxgiFormat.R16G16B16A16_FLOAT:
        f = rgba.astype(np.float32) / 255.0 if rgba.dtype == np.uint8 else rgba
        return np.ascontiguousarray(f.astype(np.float16)).tobytes()
    a = _to_u8(rgba)
    if fmt == DxgiFormat.R8G8B8A8_UNORM:
        return np.ascontiguousarray(a).tobytes()
    if backend == EncoderBackend.ETCPAK:
        return _encode_etcpak(a, fmt)
    if backend == EncoderBackend.NUMPY:
        return _encode_numpy(a, fmt)
    if backend == EncoderBackend.TEXCONV:
        return encode_texconv(a, fmt)
    raise UnsupportedError(f"unknown backend {backend!r}")
