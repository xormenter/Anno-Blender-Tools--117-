from __future__ import annotations

import pytest
from materials_stubs import fixture_text

from anno117_tools.core.errors import ReadError
from anno117_tools.core.materials.fxm_parser import parse_fxm
from anno117_tools.core.materials.material_schema import ParamKind


def test_header_and_sections() -> None:
    mat = parse_fxm(fixture_text("sample_common.fxm"))
    assert mat.name == "SampleCommon"
    assert mat.options == ("ENABLE_NORMAL_PARAMS", "ENABLE_EXTRA_PARAMS")
    assert [s.name for s in mat.sections] == ["Common", "Normal", "Vectors", "Never"]
    assert mat.sections[0].required_options == ()
    assert mat.sections[1].required_options == ("ENABLE_NORMAL_PARAMS",)


def test_params() -> None:
    mat = parse_fxm(fixture_text("sample_common.fxm"))
    common = {p.name: p for p in mat.sections[0].params}
    define = common["DIFFUSE_ENABLED"]
    assert define.kind is ParamKind.BOOL_DEFINE and define.default is False
    assert define.description == "Enables // not a comment"
    tex = common["cModelDiffTex"]
    assert tex.kind is ParamKind.TEXTURE and tex.enable_define == "DIFFUSE_ENABLED"
    color = common["cDiffuseColor"]
    assert color.kind is ParamKind.COLOR
    assert color.default == (1.0, 1.0, 1.0) and color.min == 0.0 and color.max == 2.0
    assert color.label == "Diffuse Color"

    normal = {p.name: p for p in mat.sections[1].params}
    assert normal["NORMAL_ENABLED"].default is True  # single-line define
    assert normal["cGlossFactor"].kind is ParamKind.FLOAT
    assert (normal["cGlossFactor"].min, normal["cGlossFactor"].max, normal["cGlossFactor"].default) == (0.0, 2.0, 1.0)

    vec = {p.name: p for p in mat.sections[2].params}
    assert vec["MULTI_COUNT"].kind is ParamKind.INT_DEFINE and vec["MULTI_COUNT"].default == 1
    assert vec["MULTI_COUNT"].max == 2.0
    assert vec["cTiling"].kind is ParamKind.VECTOR2 and vec["cTiling"].default == (2.0, 3.0)
    assert vec["cVec3"].kind is ParamKind.VECTOR3 and vec["cVec3"].default == (1.0, 2.0, 3.0)
    assert vec["cCount"].kind is ParamKind.INT and vec["cCount"].default == 4


def test_vector4_and_broadcast() -> None:
    mat = parse_fxm(
        "material M { section S { float4 v { default = float4(1) } color c { default = color(1, 2, 3) } } }"
    )
    v, c = mat.sections[0].params
    assert v.kind is ParamKind.VECTOR4 and v.default == (1.0, 1.0, 1.0, 1.0)
    assert c.default == (1.0, 2.0, 3.0)


def test_option_without_space_and_section_after_option_line() -> None:
    mat = parse_fxm("material M [option:A]\n{ section S [required:A] { float f { default = 1 } } }")
    assert mat.options == ("A",)
    assert mat.sections[0].required_options == ("A",)


@pytest.mark.parametrize(
    "text", ["", "section X {}", "material", "material M { section S { float f { default = 1 }", "material M { # }"]
)
def test_malformed_raises(text: str) -> None:
    with pytest.raises(ReadError):
        parse_fxm(text)
