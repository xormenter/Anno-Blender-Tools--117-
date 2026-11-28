from __future__ import annotations

import json
from pathlib import Path

import pytest
from materials_stubs import DictSource, DiskSource

from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.materials.material_schema import ParamKind
from anno117_tools.core.materials.preview_semantics import PreviewFamily, preview_slots, texture_role
from anno117_tools.core.materials.shader_catalog import SHADER_EFFECTS, ShaderCatalog


def test_build_stub(stub_source: DictSource) -> None:
    cat = ShaderCatalog.build(stub_source)
    assert cat.shader_ids() == (0, 8)
    s8 = cat.shader(8)
    assert s8 is not None and s8.effect == "model_pbr"
    assert [d.name for d, _ in s8.descriptions] == ["CutOutSample", "SampleCommon"]  # resolved by name, not file name
    assert cat.unresolved_refs() == ((8, "Missing"),)
    # only sections whose required options are enabled by the MaterialRef list
    assert s8.headings() == (
        "Main [CutOutSample]",
        "Common [SampleCommon]",
        "Normal [SampleCommon]",
        "Vectors [SampleCommon]",
    )
    assert s8.param("cGlossFactor") is not None
    assert s8.param("cHidden") is None
    assert s8.section_of("cModelNormalTex") == "Normal [SampleCommon]"
    assert s8.section_of("nope") is None
    s0 = cat.shader(0)
    assert s0 is not None and s0.headings() == ("Main [CutOutSample]",)
    assert cat.shader(99) is None


def test_json_round_trip(stub_source: DictSource) -> None:
    cat = ShaderCatalog.build(stub_source)
    data = json.loads(json.dumps(cat.to_json()))
    again = ShaderCatalog.from_json(data)
    assert again.shader_ids() == cat.shader_ids()
    assert again.shader(8) == cat.shader(8)
    assert again.unresolved_refs() == cat.unresolved_refs()


def test_effect_for_headings(stub_source: DictSource) -> None:
    cat = ShaderCatalog.build(stub_source)
    assert cat.effect_for_headings(["Main [CutOutSample]"]) == 0
    assert cat.effect_for_headings(["Main [CutOutSample]", "Common [SampleCommon]", "Normal [SampleCommon]"]) == 8
    assert cat.effect_for_headings(["Unknown [X]"]) is None


def test_load_or_build_cache(stub_source: DictSource, tmp_path: Path) -> None:
    cache = tmp_path / "sub" / "catalog.json"
    first = ShaderCatalog.load_or_build(stub_source, cache, "fp1")
    assert cache.exists()
    empty = DictSource({})
    assert ShaderCatalog.load_or_build(empty, cache, "fp1").shader_ids() == first.shader_ids()  # from cache
    assert ShaderCatalog.load_or_build(empty, cache, "fp2").shader_ids() == ()  # fingerprint changed
    cache.write_text("{broken", encoding="utf-8")
    assert ShaderCatalog.load_or_build(stub_source, cache, "fp1").shader_ids() == first.shader_ids()


def test_bad_fxm_is_skipped(stub_source: DictSource) -> None:
    path = DataPath.of("data/shaders/materials/broken.fxm")
    stub_source.files[path.key] = (path, b"material {{{")
    assert ShaderCatalog.build(stub_source).shader_ids() == (0, 8)


def test_preview_semantics_neutral(stub_source: DictSource) -> None:
    cat = ShaderCatalog.build(stub_source)
    s8 = cat.shader(8)
    assert s8 is not None
    slots = preview_slots(s8)
    assert slots.family is PreviewFamily.PBR
    assert slots.diffuse_tex == "cModelDiffTex" and slots.normal_tex == "cModelNormalTex"
    assert slots.metal_tex is None and slots.alpha_mode == "CLIP"
    s0 = cat.shader(0)
    assert s0 is not None
    assert preview_slots(s0).family is PreviewFamily.CLOTH


def test_texture_role() -> None:
    assert texture_role("cModelDiffTex") == "diffuse"
    assert texture_role("cModelNormalTex") == "normal"
    assert texture_role("cModelMetallicTex") == "metal"
    assert texture_role("cHeightMap") == "height"
    assert texture_role("cDyeMask") == "mask"
    assert texture_role("cNightGlowMap") == "mask"
    assert texture_role("cGlossTex") == "other"


@pytest.mark.corpus
def test_corpus(game_source: DiskSource) -> None:
    cat = ShaderCatalog.build(game_source)
    assert cat.unresolved_refs() == ()
    for sid in (0, 1, 2, 4, 5, 6, 7, 8, 9, 11, 12, 14, 18, 19, 20, 21, 22, 23, 24, 26):
        assert cat.shader(sid) is not None, sid
        assert SHADER_EFFECTS[sid] == cat.shader(sid).effect  # type: ignore[union-attr]
    s8 = cat.shader(8)
    assert s8 is not None
    heads = s8.headings()
    assert "Common [ModelCommon]" in heads and "Common [PhysicallyBasedSubstance]" in heads
    for flag, tex in (
        ("DIFFUSE_ENABLED", "cModelDiffTex"),
        ("NORMAL_ENABLED", "cModelNormalTex"),
        ("METALLIC_TEX_ENABLED", "cModelMetallicTex"),
        ("DYE_MASK_ENABLED", "cDyeMask"),
        ("NIGHT_GLOW_ENABLED", "cNightGlowMap"),
        ("HEIGHT_MAP_ENABLED", "cHeightMap"),
    ):
        f, t = s8.param(flag), s8.param(tex)
        assert f is not None and f.kind is ParamKind.BOOL_DEFINE, flag
        assert t is not None and t.kind is ParamKind.TEXTURE and t.enable_define == flag, tex
    assert cat.effect_for_headings(heads) == 8
