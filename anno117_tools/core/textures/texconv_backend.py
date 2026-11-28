"""Optional encoder: Microsoft texconv.exe through a subprocess. Never required."""

from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from ..errors import UnsupportedError, WriteError
from .dds_writer import DxgiFormat, write_dds

log = logging.getLogger(__name__)

_NAMES: dict[int, str] = {
    DxgiFormat.BC1_UNORM: "BC1_UNORM",
    DxgiFormat.BC4_UNORM: "BC4_UNORM",
    DxgiFormat.BC5_UNORM: "BC5_UNORM",
    DxgiFormat.BC7_UNORM: "BC7_UNORM",
}


def find_texconv(explicit: str | Path | None = None) -> Path | None:
    """Locate texconv.exe: the given path, else PATH. None when not found."""
    if explicit:
        p = Path(explicit)
        return p if p.is_file() else None
    found = shutil.which("texconv") or shutil.which("texconv.exe")
    return Path(found) if found else None


def encode_texconv(rgba8: NDArray[np.uint8], fmt: DxgiFormat, texconv: str | Path | None = None) -> bytes:
    """Encode one mip level (H, W, 4 uint8) with texconv; returns the raw block data (no header)."""
    exe = find_texconv(texconv)
    if exe is None:
        raise UnsupportedError("texconv.exe not found")
    if fmt not in _NAMES:
        raise UnsupportedError(f"texconv backend does not encode {fmt!r}")
    h, w = rgba8.shape[:2]
    with tempfile.TemporaryDirectory(prefix="anno_texconv_") as tmp:
        src = Path(tmp) / "in.dds"
        out_dir = Path(tmp) / "out"
        out_dir.mkdir()
        raw = np.ascontiguousarray(rgba8).tobytes()
        src.write_bytes(write_dds([raw], w, h, DxgiFormat.R8G8B8A8_UNORM))
        cmd = [str(exe), "-nologo", "-f", _NAMES[fmt], "-m", "1", "-y", "-o", str(out_dir), str(src)]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        result = out_dir / "in.dds"
        if res.returncode != 0 or not result.is_file():
            log.error("texconv failed: %s", (res.stdout + res.stderr)[-500:])
            raise WriteError(f"texconv failed with code {res.returncode}")
        data = result.read_bytes()
    offset = 148 if data[84:88] == b"DX10" else 128
    return data[offset:]
