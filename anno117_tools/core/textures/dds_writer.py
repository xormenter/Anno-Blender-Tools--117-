"""DDS container writer (DX10 header, mip chain)."""

from __future__ import annotations

import struct
from collections.abc import Sequence
from enum import IntEnum

from ..errors import WriteError


class DxgiFormat(IntEnum):
    """The DXGI formats the addon writes."""

    R16G16B16A16_FLOAT = 10
    R8G8B8A8_UNORM = 28
    BC1_UNORM = 71
    BC4_UNORM = 80
    BC5_UNORM = 83
    BC7_UNORM = 98


_DDSD_FLAGS = 0x1 | 0x2 | 0x4 | 0x1000 | 0x20000 | 0x80000  # CAPS HEIGHT WIDTH PIXELFORMAT MIPMAPCOUNT LINEARSIZE
_DDPF_FOURCC = 0x4
_CAPS = 0x1000 | 0x400000 | 0x8  # TEXTURE MIPMAP COMPLEX
_BLOCK_BYTES: dict[int, int] = {
    DxgiFormat.BC1_UNORM: 8,
    DxgiFormat.BC4_UNORM: 8,
    DxgiFormat.BC5_UNORM: 16,
    DxgiFormat.BC7_UNORM: 16,
}
_PIXEL_BYTES: dict[int, int] = {DxgiFormat.R8G8B8A8_UNORM: 4, DxgiFormat.R16G16B16A16_FLOAT: 8}


def level_size(width: int, height: int, dxgi_format: int) -> int:
    """Byte size of one mip level of the given dimensions."""
    if dxgi_format in _BLOCK_BYTES:
        return ((width + 3) // 4) * ((height + 3) // 4) * _BLOCK_BYTES[dxgi_format]
    if dxgi_format in _PIXEL_BYTES:
        return width * height * _PIXEL_BYTES[dxgi_format]
    raise WriteError(f"unsupported DXGI format {dxgi_format}")


def write_dds(levels: Sequence[bytes], width: int, height: int, dxgi_format: int) -> bytes:
    """Build a DX10 DDS file from already encoded mip levels (level 0 first).

    Each level's length is checked against the expected size for its dimensions.
    """
    if not levels:
        raise WriteError("DDS needs at least one mip level")
    w, h = width, height
    for i, level in enumerate(levels):
        expected = level_size(w, h, dxgi_format)
        if len(level) != expected:
            raise WriteError(f"mip {i} ({w}x{h}) has {len(level)} bytes, expected {expected}")
        w, h = max(1, w // 2), max(1, h // 2)
    header = struct.pack(
        "<4sIIIIIII11I",
        b"DDS ",
        124,
        _DDSD_FLAGS,
        height,
        width,
        level_size(width, height, dxgi_format),
        0,
        len(levels),
        *([0] * 11),
    )
    pixel_format = struct.pack("<II4sIIIII", 32, _DDPF_FOURCC, b"DX10", 0, 0, 0, 0, 0)
    tail = struct.pack("<IIIII", _CAPS, 0, 0, 0, 0)
    dx10 = struct.pack("<IIIII", int(dxgi_format), 3, 0, 1, 0)
    return header + pixel_format + tail + dx10 + b"".join(levels)
