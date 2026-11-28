from __future__ import annotations

import pytest

from anno117_tools.core.errors import UnsupportedError
from anno117_tools.core.geometry.vertex_format import KNOWN_FORMATS, VertexFormat


def test_known_formats_parse() -> None:
    assert len(KNOWN_FORMATS) == 12
    for name in KNOWN_FORMATS:
        fmt = VertexFormat.parse(name)
        assert fmt.name == name
        assert fmt.stride == sum(e.size for e in fmt.elements)
        offs = 0
        for e in fmt.elements:
            assert e.offset == offs
            offs += e.size
        assert fmt.describe()
        assert len(fmt.to_vendor()) == len(fmt.elements)


def test_standard_layout() -> None:
    fmt = VertexFormat.parse("P4h_N4b_G4b_B4b_T2h")
    assert fmt.stride == 8 + 4 + 4 + 4 + 4
    assert fmt.has("N") and not fmt.has("C")
    assert fmt.describe() == "positions half, normals byte, tangents byte, bitangents byte, 1 UV set"
    assert VertexFormat.parse("P4h_N4b_G4b_B4b_T2h_C4b_C4b").count("C") == 2
    assert "4 weights/vertex" in VertexFormat.parse("P4h_N4b_G4b_B4b_T2h_I4b_W4b").describe()


def test_c4h_and_roundtrip_vendor() -> None:
    fmt = VertexFormat.parse("P3f_N4b_G4b_B4b_T2f_T2f_C4h")
    assert fmt.elements[-1].size == 8
    assert VertexFormat.from_vendor(fmt.to_vendor()) == fmt


@pytest.mark.parametrize("name", ["P4h_N4b_G4b_B4b_T2h_I4b ", "", "N4b", "P4h_X4b", "P4h_C4f", "P4h_N3b"])
def test_rejects_garbage(name: str) -> None:
    with pytest.raises(UnsupportedError):
        VertexFormat.parse(name)
