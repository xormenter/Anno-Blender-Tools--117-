from __future__ import annotations

import struct
import time
from pathlib import Path

import numpy as np
import pytest

from anno117_tools.core.errors import UnsupportedError, WriteError
from anno117_tools.core.textures import bc_encoder
from anno117_tools.core.textures.bc_encoder import EncoderBackend, available_backends, encode
from anno117_tools.core.textures.dds_writer import DxgiFormat, level_size, write_dds
from anno117_tools.core.textures.encode_worker import encode_texture_job, run_jobs
from anno117_tools.core.textures.mipmaps import build_mips
from anno117_tools.core.textures.texconv_backend import find_texconv
from anno117_tools.core.textures.texture_export_plan import TextureJob, format_for_role

HAS_ETCPAK = EncoderBackend.ETCPAK in available_backends()


def gradient(h: int = 64, w: int = 64) -> np.ndarray:
    y, x = np.mgrid[0:h, 0:w]
    a = np.zeros((h, w, 4), np.uint8)
    a[..., 0] = x * 255 // max(w - 1, 1)
    a[..., 1] = y * 255 // max(h - 1, 1)
    a[..., 2] = (x + y) * 255 // max(h + w - 2, 1)
    a[..., 3] = 255
    return a


def psnr(a: np.ndarray, b: np.ndarray) -> float:
    mse = float(np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2))
    return 99.0 if mse == 0 else 10 * np.log10(255.0**2 / mse)


def decode_bc4(data: bytes, w: int, h: int) -> np.ndarray:
    bw, bh = (w + 3) // 4, (h + 3) // 4
    out = np.zeros((bh * 4, bw * 4), np.uint8)
    for b in range(bw * bh):
        blk = data[b * 8 : b * 8 + 8]
        a0, a1 = blk[0], blk[1]
        bits = int.from_bytes(blk[2:8], "little")
        if a0 > a1:
            pal = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
        else:
            pal = [a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255]
        for p in range(16):
            out[(b // bw) * 4 + p // 4, (b % bw) * 4 + p % 4] = pal[(bits >> (3 * p)) & 7]
    return out[:h, :w]


def decode_bc1(data: bytes, w: int, h: int) -> np.ndarray:
    bw, bh = (w + 3) // 4, (h + 3) // 4
    out = np.zeros((bh * 4, bw * 4, 3), np.uint8)

    def ex(c: int) -> np.ndarray:
        r, g, b = (c >> 11) & 31, (c >> 5) & 63, c & 31
        return np.array([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)])

    for b in range(bw * bh):
        c0, c1, bits = struct.unpack_from("<HHI", data, b * 8)
        p0, p1 = ex(c0), ex(c1)
        pal = [p0, p1, (2 * p0 + p1) // 3, (p0 + 2 * p1) // 3] if c0 > c1 else [p0, p1, (p0 + p1) // 2, 0 * p0]
        for p in range(16):
            out[(b // bw) * 4 + p // 4, (b % bw) * 4 + p % 4] = pal[(bits >> (2 * p)) & 3]
    return out[:h, :w]


def parse_header(data: bytes) -> dict[str, int]:
    assert data[:4] == b"DDS "
    size, flags, h, w, linear, _depth, mips = struct.unpack_from("<7I", data, 4)
    assert size == 124
    assert struct.unpack_from("<I", data, 76)[0] == 32  # pixel format size
    assert data[84:88] == b"DX10"
    dxgi, dim, _misc, arr, _misc2 = struct.unpack_from("<5I", data, 128)
    return {"flags": flags, "h": h, "w": w, "linear": linear, "mips": mips, "dxgi": dxgi, "dim": dim, "arr": arr}


@pytest.mark.parametrize(
    "fmt",
    [
        DxgiFormat.BC1_UNORM,
        DxgiFormat.BC4_UNORM,
        DxgiFormat.BC5_UNORM,
        DxgiFormat.BC7_UNORM,
        DxgiFormat.R8G8B8A8_UNORM,
        DxgiFormat.R16G16B16A16_FLOAT,
    ],
)
def test_header_bytes(fmt: DxgiFormat) -> None:
    w, h = 32, 16
    levels = []
    lw, lh = w, h
    while True:
        levels.append(bytes(level_size(lw, lh, fmt)))
        if lw == 1 and lh == 1:
            break
        lw, lh = max(1, lw // 2), max(1, lh // 2)
    data = write_dds(levels, w, h, fmt)
    hd = parse_header(data)
    assert (hd["w"], hd["h"], hd["mips"], hd["dxgi"], hd["dim"], hd["arr"]) == (w, h, len(levels), int(fmt), 3, 1)
    assert hd["flags"] & 0x20000  # MIPMAPCOUNT
    assert hd["linear"] == level_size(w, h, fmt)
    assert len(data) == 148 + sum(map(len, levels))


def test_dxgi_values() -> None:
    assert [
        int(f)
        for f in (
            DxgiFormat.BC1_UNORM,
            DxgiFormat.BC4_UNORM,
            DxgiFormat.BC5_UNORM,
            DxgiFormat.BC7_UNORM,
            DxgiFormat.R8G8B8A8_UNORM,
            DxgiFormat.R16G16B16A16_FLOAT,
        )
    ] == [71, 80, 83, 98, 28, 10]


def test_write_dds_rejects_bad_size() -> None:
    with pytest.raises(WriteError):
        write_dds([b"\0" * 3], 4, 4, DxgiFormat.BC1_UNORM)
    with pytest.raises(WriteError):
        write_dds([], 4, 4, DxgiFormat.BC1_UNORM)


def test_mip_count_and_sizes() -> None:
    mips = build_mips(np.zeros((128, 256, 4), np.uint8), srgb=False)
    assert len(mips) == 9
    assert mips[0].shape == (128, 256, 4) and mips[-1].shape == (1, 1, 4)
    assert mips[1].shape == (64, 128, 4)


def test_mips_odd_and_srgb() -> None:
    mips = build_mips(np.full((5, 3, 4), 200, np.uint8), srgb=True)
    assert [m.shape[:2] for m in mips] == [(5, 3), (2, 1), (1, 1)]
    assert np.allclose(mips[-1], 200 / 255, atol=1e-4)
    chk = np.zeros((2, 2, 4), np.uint8)
    chk[..., 3] = 255
    chk[0, 0, :3] = 255
    chk[1, 1, :3] = 255
    lin = build_mips(chk, srgb=True)[1][0, 0, 0]
    flat = build_mips(chk, srgb=False)[1][0, 0, 0]
    assert abs(flat - 0.5) < 1e-6 and lin > 0.7  # averaging in linear light is brighter


def test_numpy_bc1_psnr() -> None:
    img = gradient(64, 64)
    data = encode(img, DxgiFormat.BC1_UNORM, EncoderBackend.NUMPY)
    assert len(data) == 16 * 16 * 8
    assert psnr(decode_bc1(data, 64, 64), img[..., :3]) > 35


def test_numpy_bc4_psnr_and_nonmultiple() -> None:
    img = gradient(30, 45)
    data = encode(img, DxgiFormat.BC4_UNORM, EncoderBackend.NUMPY)
    assert len(data) == 8 * 12 * 8
    assert psnr(decode_bc4(data, 45, 30), img[..., 0]) > 35


def test_numpy_bc5_size_and_float_input() -> None:
    img = gradient(8, 8).astype(np.float32) / 255.0
    assert len(encode(img, DxgiFormat.BC5_UNORM, EncoderBackend.NUMPY)) == 4 * 16


def test_numpy_flat_block_and_bc7_unsupported() -> None:
    flat = np.full((4, 4, 4), 77, np.uint8)
    data = encode(flat, DxgiFormat.BC1_UNORM, EncoderBackend.NUMPY)
    assert int(np.abs(decode_bc1(data, 4, 4).astype(int) - 77).max()) <= 4
    with pytest.raises(UnsupportedError):
        encode(flat, DxgiFormat.BC7_UNORM, EncoderBackend.NUMPY)


def test_raw_formats() -> None:
    a = gradient(4, 4)
    assert encode(a, DxgiFormat.R8G8B8A8_UNORM, EncoderBackend.NUMPY) == a.tobytes()
    assert len(encode(a, DxgiFormat.R16G16B16A16_FLOAT, EncoderBackend.NUMPY)) == 4 * 4 * 8


def test_backends_and_missing_texconv() -> None:
    assert EncoderBackend.NUMPY in available_backends()
    missing = "Z:/nope/texconv.exe"  # fake path
    assert find_texconv(missing) is None
    with pytest.raises(UnsupportedError):
        bc_encoder.encode_texconv(np.zeros((4, 4, 4), np.uint8), DxgiFormat.BC7_UNORM, missing)


def test_missing_etcpak(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bc_encoder, "_load_etcpak", lambda: None)
    assert EncoderBackend.ETCPAK not in available_backends()
    with pytest.raises(UnsupportedError):
        encode(gradient(4, 4), DxgiFormat.BC7_UNORM, EncoderBackend.ETCPAK)


@pytest.mark.skipif(not HAS_ETCPAK, reason="etcpak missing")
def test_etcpak_bc7_and_bc1_sizes() -> None:
    img = gradient(30, 45)
    assert len(encode(img, DxgiFormat.BC7_UNORM, EncoderBackend.ETCPAK)) == 16 * 8 * 12
    d1 = encode(gradient(64, 64), DxgiFormat.BC1_UNORM, EncoderBackend.ETCPAK)
    assert psnr(decode_bc1(d1, 64, 64), gradient(64, 64)[..., :3]) > 30


def test_format_for_role_table() -> None:
    f = format_for_role
    assert f("diffuse", 256, 256) == DxgiFormat.BC7_UNORM
    assert f("normal", 256, 256) == DxgiFormat.BC7_UNORM
    assert f("metal", 256, 256) == DxgiFormat.BC7_UNORM
    assert f("height", 256, 256) == DxgiFormat.BC4_UNORM
    assert f("night_glow", 256, 256) == DxgiFormat.BC1_UNORM
    assert f("dye_mask", 256, 256) == DxgiFormat.BC1_UNORM
    assert f("dye_mask", 256, 16) == DxgiFormat.R8G8B8A8_UNORM
    assert f("dye_mask", 16, 256) == DxgiFormat.R8G8B8A8_UNORM
    assert f("mystery", 256, 256) == DxgiFormat.R8G8B8A8_UNORM


def test_encode_job_numpy_writes_valid_dds(tmp_path: Path) -> None:
    job = TextureJob("height", tmp_path / "sub" / "h", rgba=gradient(32, 64), quality_levels=(0, 1), backend="NUMPY")
    out = encode_texture_job(job)
    assert out == tmp_path / "sub" / "h_0.dds"
    hd = parse_header(out.read_bytes())
    assert (hd["w"], hd["h"], hd["mips"], hd["dxgi"]) == (64, 32, 7, 80)
    hd1 = parse_header((tmp_path / "sub" / "h_1.dds").read_bytes())
    assert (hd1["w"], hd1["h"]) == (32, 16)


def test_run_jobs_two_workers(tmp_path: Path) -> None:
    backend = "ETCPAK" if HAS_ETCPAK else "NUMPY"
    role = "diffuse" if HAS_ETCPAK else "height"
    jobs = [TextureJob(role, tmp_path / f"t{i}", rgba=gradient(32, 32), backend=backend) for i in range(2)]
    results = run_jobs(jobs, 2)
    assert all(r.error is None and r.path is not None and r.path.is_file() for r in results)
    assert sorted(p.name for p in tmp_path.glob("*.dds")) == ["t0_0.dds", "t1_0.dds"]


def test_run_jobs_failure_is_isolated(tmp_path: Path) -> None:
    bad = TextureJob("height", tmp_path / "bad")  # no pixel source
    good = TextureJob("height", tmp_path / "good", rgba=gradient(8, 8), backend="NUMPY")
    res = run_jobs([bad, good], 1)
    assert res[0].error is not None and res[0].path is None
    assert res[1].path is not None


def _noisy(size: int) -> np.ndarray:
    rng = np.random.default_rng(1)
    noise = rng.integers(-20, 20, (size, size, 4))
    return np.clip(gradient(size, size).astype(np.int16) + noise, 0, 255).astype(np.uint8)


@pytest.mark.skipif(not HAS_ETCPAK, reason="etcpak missing")
def test_noisy_bc7_with_full_mips(tmp_path: Path) -> None:
    encode_texture_job(TextureJob("diffuse", tmp_path / "noisy", rgba=_noisy(256)))
    assert (tmp_path / "noisy_0.dds").stat().st_size > 256 * 256  # BC7 top level alone is 1 byte per pixel


@pytest.mark.slow
@pytest.mark.skipif(not HAS_ETCPAK, reason="etcpak missing")
def test_timing_2048_bc7(tmp_path: Path) -> None:
    img = _noisy(2048)
    t = time.perf_counter()
    encode_texture_job(TextureJob("diffuse", tmp_path / "big", rgba=img))
    elapsed = time.perf_counter() - t
    assert (tmp_path / "big_0.dds").stat().st_size > 4_000_000
    assert elapsed < 60, f"BC7 2048 with full mips took {elapsed:.1f}s"
