"""Blender tests for texture export: packing, encoding, skip of unchanged images."""

from __future__ import annotations

import importlib.util
import time
from collections.abc import Iterator
from pathlib import Path

import bpy
import numpy as np
import pytest

from anno117_tools.bridge.mapping.extract_context import ExtractContext, ImageExport
from anno117_tools.bridge.mapping.mapper_registry import MapperRegistry
from anno117_tools.bridge.services.export_service import ExportService
from anno117_tools.bridge.services.export_steps import texture_step
from anno117_tools.bridge.textures.texture_export import image_hash, image_to_rgba, pack_channels
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.errors import ExportBlockedError
from anno117_tools.core.infra.settings import Settings
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.validation.issue import Severity

PATH = "data/test/maps/x_diff.psd"

needs_etcpak = pytest.mark.skipif(
    importlib.util.find_spec("etcpak") is None, reason="etcpak not importable in Blender (set ANNO117_EXTRA_DEPS)"
)


def _image(name: str, size: int, pixels: np.ndarray | None = None) -> bpy.types.Image:
    image = bpy.data.images.new(name, size, size, alpha=True)
    if pixels is None:
        rng = np.random.default_rng(1)
        pixels = rng.random((size, size, 4), dtype=np.float32)
    image.pixels.foreach_set(np.ascontiguousarray(pixels[::-1]).ravel())
    return image


@pytest.fixture(autouse=True)
def _cleanup() -> Iterator[None]:
    yield
    for image in list(bpy.data.images):
        bpy.data.images.remove(image)


def _ctx(tmp_path: Path, workers: int = 1) -> ExtractContext:
    settings = Settings(game_dir=None, cache_dir=tmp_path, worker_count=workers)
    return ExtractContext(
        registry=SchemaRegistry.load_default(), mappers=MapperRegistry([]), settings=settings, depsgraph=None
    )


def _export(ctx: ExtractContext, image: bpy.types.Image, role: str, path: str = PATH) -> None:
    image.anno.data_path = path
    image.anno.role = role
    ctx.image_exports.append(ImageExport(DataPath.of(path), image, role))


def test_image_to_rgba_is_top_down() -> None:
    pixels = np.zeros((4, 4, 4), dtype=np.float32)
    pixels[0, :, 0] = 1.0  # top row red
    image = _image("topdown", 4, pixels)
    out = image_to_rgba(image)
    assert out.shape == (4, 4, 4)
    assert np.allclose(out[0, :, 0], 1.0) and np.allclose(out[3, :, 0], 0.0)


def test_image_hash_changes_with_pixels() -> None:
    image = _image("h", 8)
    first = image_hash(image)
    assert image_hash(image) == first
    image.pixels[0] = 1.0 - image.pixels[0]
    assert image_hash(image) != first


@needs_etcpak
def test_export_writes_dds_then_second_export_writes_nothing(tmp_path: Path) -> None:
    image = _image("x_diff", 64)
    ctx = _ctx(tmp_path)
    _export(ctx, image, "diffuse")
    planned = texture_step.plan_textures(ctx)
    assert [p.data_path.text for p in planned] == ["data/test/maps/x_diff_0.dds"]
    mod = tmp_path / "mod"
    written, _ = ExportService.write_files(planned, mod)
    assert len(written) == 1
    dds = mod / "data/test/maps/x_diff_0.dds"
    assert dds.is_file() and dds.read_bytes()[:4] == b"DDS "
    loaded = bpy.data.images.load(str(dds))
    assert tuple(loaded.size) == (64, 64)
    assert image.anno.source_hash == image_hash(image)

    ctx2 = _ctx(tmp_path)
    _export(ctx2, image, "diffuse")
    assert texture_step.plan_textures(ctx2) == []


@needs_etcpak
def test_normal_packing_puts_gloss_into_alpha(tmp_path: Path) -> None:
    normal = np.zeros((16, 16, 4), dtype=np.float32)
    normal[..., 0] = 0.5
    normal[..., 1] = 0.5
    normal[..., 2] = 1.0
    gloss = np.zeros((16, 16, 4), dtype=np.float32)
    gloss[..., :3] = 0.75
    gloss[..., 3] = 1.0
    n_img = _image("n", 16, normal)
    g_img = _image("g", 16, gloss)
    packed = pack_channels({"normal": n_img, "gloss": g_img, "glow": None}, "normal")
    assert np.allclose(packed[..., 0], 0.5, atol=0.01) and np.allclose(packed[..., 3], 0.75, atol=0.01)
    assert np.allclose(packed[..., 2], 0.0, atol=0.01)

    n_img["anno_pack_gloss"] = "g"
    ctx = _ctx(tmp_path)
    _export(ctx, n_img, "normal", "data/test/maps/x_norm.psd")
    planned = texture_step.plan_textures(ctx)
    ExportService.write_files(planned, tmp_path / "mod")
    loaded = bpy.data.images.load(str(tmp_path / "mod/data/test/maps/x_norm_0.dds"))
    probe = image_to_rgba(loaded)[8, 8]
    assert abs(float(probe[3]) - 0.75) < 0.05
    assert abs(float(probe[0]) - 0.5) < 0.05


def test_metal_packing_uses_ao_alpha() -> None:
    metal = _image("m", 8, np.full((8, 8, 4), 0.25, dtype=np.float32))
    packed = pack_channels({"metal": metal, "ao": None}, "metal")
    assert np.allclose(packed[..., 0], 0.25, atol=0.01) and np.allclose(packed[..., 3], 1.0, atol=0.01)


def test_encode_failure_blocks_with_issue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    image = _image("bad", 8)
    ctx = _ctx(tmp_path)
    _export(ctx, image, "diffuse")
    monkeypatch.setattr(texture_step, "_backend", lambda _ctx: "BOGUS")
    with pytest.raises(ExportBlockedError):
        texture_step.plan_textures(ctx)
    assert any(i.code == "texture.encode_failed" and i.severity == Severity.ERROR for i in ctx.issues)
    assert image.anno.source_hash == ""


@needs_etcpak
def test_encode_timing_1024(tmp_path: Path) -> None:
    image = _image("big", 1024)
    ctx = _ctx(tmp_path)
    _export(ctx, image, "diffuse")
    start = time.perf_counter()
    planned = texture_step.plan_textures(ctx)
    elapsed = time.perf_counter() - start
    assert len(planned) == 1
    assert elapsed < 60, f"encoding a 1024 texture took {elapsed:.1f}s"
