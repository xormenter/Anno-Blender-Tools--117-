from __future__ import annotations

from materials_stubs import DictSource, fixture_text

from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.materials.fx_source_reader import read_effect, resolve_includes


def test_read_effect() -> None:
    fx = read_effect(fixture_text("sample_effect.fx"))
    names = [r.name for r in fx.material_refs]
    assert names == ["CutOutSample", "SampleCommon", "Missing"]  # commented one ignored
    assert fx.material_refs[0].options == ()
    assert fx.material_refs[1].options == ("ENABLE_NORMAL_PARAMS", "ENABLE_EXTRA_PARAMS", "ENABLE_OTHER")
    assert fx.includes == ("../include/a.fxh",)


def test_duplicate_refs_merge() -> None:
    fx = read_effect("MaterialRef A[X];\nMaterialRef A[Y, X];")
    assert len(fx.material_refs) == 1 and fx.material_refs[0].options == ("X", "Y")


def test_resolve_includes() -> None:
    fs = DictSource(
        {
            "data/shaders/include/a.fxh": b'int a;\n#include "b.fxh"\n',
            "data/shaders/include/b.fxh": b'int b;\n#include "a.fxh"\n',
        }
    )
    text = '#include "../include/a.fxh"\n#include "nope.fxh"\n'
    out = resolve_includes(text, fs, DataPath.of("data/shaders/fx"))
    assert "int a;" in out and "int b;" in out
    assert "include skipped: a.fxh" in out  # cycle
    assert "include not found: nope.fxh" in out
