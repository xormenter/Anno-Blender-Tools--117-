from __future__ import annotations

from anno117_tools.core.geometry.vertex_format import KNOWN_FORMATS
from anno117_tools.core.geometry.vertex_format_rules import derive_vertex_format as d


def test_default() -> None:
    assert d(None, False, 0, 0, 1, None) == "P4h_N4b_G4b_B4b_T2h"


def test_skinned() -> None:
    assert d(None, True, 1, 0, 1, None) == "P4h_N4b_G4b_B4b_T2h_I4b"
    assert d(None, True, 4, 0, 1, None) == "P4h_N4b_G4b_B4b_T2h_I4b_W4b"


def test_plants_two_colours() -> None:
    assert d(None, False, 0, 2, 1, None) == "P4h_N4b_G4b_B4b_T2h_C4b_C4b"
    assert d(None, False, 0, 1, 1, None) == "P4h_N4b_G4b_B4b_T2h_C4b"
    assert d(None, False, 0, 5, 1, None) == "P4h_N4b_G4b_B4b_T2h_C4b_C4b"


def test_two_uv_sets() -> None:
    assert d(None, False, 0, 0, 2, None) == "P3f_N4b_G4b_B4b_T2f_T2f_C4b"


def test_current_wins_when_compatible() -> None:
    cloth = "P3f_N3f_G3f_B3f_T2f_C4c"
    assert d(None, False, 0, 1, 1, cloth) == cloth
    decal = "P4h_N4b_T2h_C4b"
    assert d(None, False, 0, 1, 1, decal) == decal
    assert d(None, False, 0, 0, 1, "P4h_N4b_G4b_B4b_T2h_C4b") == "P4h_N4b_G4b_B4b_T2h_C4b"


def test_current_replaced_when_incompatible() -> None:
    assert d(None, False, 0, 2, 1, "P4h_N4b_G4b_B4b_T2h_C4b") == "P4h_N4b_G4b_B4b_T2h_C4b_C4b"
    assert d(None, True, 4, 0, 1, "P4h_N4b_G4b_B4b_T2h_I4b") == "P4h_N4b_G4b_B4b_T2h_I4b_W4b"
    assert d(None, False, 0, 0, 1, "P4h_N4b_G4b_B4b_T2h_I4b") == "P4h_N4b_G4b_B4b_T2h"
    assert d(None, False, 0, 0, 1, "garbage ") == "P4h_N4b_G4b_B4b_T2h"
    assert d(None, False, 0, 0, 1, "P4h") == "P4h_N4b_G4b_B4b_T2h"


def test_results_are_known_formats() -> None:
    for skinned, bones, colors, uvs in [
        (False, 0, 0, 1),
        (True, 1, 0, 1),
        (True, 3, 0, 1),
        (False, 0, 2, 1),
        (False, 0, 0, 2),
    ]:
        assert d(None, skinned, bones, colors, uvs, None) in KNOWN_FORMATS
