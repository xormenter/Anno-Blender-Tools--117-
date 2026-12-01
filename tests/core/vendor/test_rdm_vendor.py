"""Tests of the vendored, patched anno-toolbox rdm slice (round trips on self-written files)."""

from __future__ import annotations

import os
import random
import struct
from pathlib import Path

import pytest

from anno117_tools.vendor.annotoolbox_formats import rdmlayout
from anno117_tools.vendor.annotoolbox_formats.rdmread import (
    CRdmReadError,
    SJoint,
    SMaterial,
    SSkeleton,
    read_rdm,
)
from anno117_tools.vendor.annotoolbox_formats.rdmwrite import (
    FORMAT_P4H_N4B_G4B_B4B_T2H,
    FORMAT_P4H_N4B_G4B_B4B_T2H_I4B_W4B,
    SRdmMeshData,
    SRdmSubmesh,
    write_file,
    write_rdm,
)
from tools.dev_paths import FIXTURES_DIR, REPO_ROOT

FIXTURES: Path = FIXTURES_DIR / "rdm"


def _triangle(attributes: tuple, stride: int, extra: bytes = b"") -> SRdmMeshData:
    vertices = b"".join(
        struct.pack("<4e", x, y, 0.0, 1.0) + bytes([128, 128, 255, 0]) * 3 + struct.pack("<2e", x, y) + extra
        for x, y in ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0))
    )
    return SRdmMeshData(
        name="tri_lod0",
        vertices=vertices,
        stride=stride,
        attributes=attributes,
        indices=[0, 1, 2],
        materials=["mat_ä"],
        submeshes=[SRdmSubmesh(0, 3, 0)],
        bbox=(0.0, 0.0, 0.0, 1.0, 1.0, 0.0),
        export_name="Model_Default",
        export_material="FbxConverter.exe",
    )


def static_rdm() -> bytes:
    """A 1-triangle static rdm with the 117 extras (third export string, LOD floats)."""
    return write_rdm(
        _triangle(FORMAT_P4H_N4B_G4B_B4B_T2H, 24),
        export_path="D:/Projects/tri_lod0.fbx",  # fake path
        header1_floats=(0.5, 0.25),
    )


def skinned_rdm() -> bytes:
    """A 1-triangle mesh skinned to a 2-joint skeleton."""
    mesh = _triangle(FORMAT_P4H_N4B_G4B_B4B_T2H_I4B_W4B, 32, bytes([0, 1, 0, 0, 200, 55, 0, 0]))
    mesh.skeleton, mesh.bones_per_vertex = 0, 3
    joints = [
        SJoint("root", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), None, (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)),
        SJoint("child", (0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0), 0, (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)),
    ]
    return write_rdm(mesh, skeletons=[SSkeleton(joints, 0)])


def empty_skeleton_rdm() -> bytes:
    """A static triangle with a skeleton of 0 joints (as 117's dlc03 ship_01)."""
    return write_rdm(_triangle(FORMAT_P4H_N4B_G4B_B4B_T2H, 24), skeletons=[SSkeleton([], 0)])


BUILDERS = {
    "static_tri.rdm": static_rdm,
    "skinned_2joints.rdm": skinned_rdm,
    "skeleton_0joints.rdm": empty_skeleton_rdm,
}


@pytest.mark.parametrize("name", sorted(BUILDERS))
def test_write_read_write_is_byte_exact(name: str) -> None:
    data = BUILDERS[name]()
    rdm = read_rdm(data)
    assert write_file(rdm) == data
    assert read_rdm(write_file(rdm)) == rdm


@pytest.mark.parametrize("name", sorted(BUILDERS))
def test_fixture_matches_writer(name: str) -> None:
    assert (FIXTURES / name).read_bytes() == BUILDERS[name]()


def test_static_fields_kept() -> None:
    rdm = read_rdm(static_rdm())
    assert rdm.header1_size == 0x34
    assert rdm.export_path == "D:/Projects/tri_lod0.fbx"  # fake path
    assert rdm.header1_floats == (0.5, 0.25)
    assert rdm.materials == [SMaterial("mat_ä", "", 0xFFFFFFFF)]
    assert rdm.meshes[0].indices == [0, 1, 2]


def test_latin1_string_bytes_kept() -> None:
    data = static_rdm()
    assert b"mat_\xe4" in data  # D6: one byte per char, not utf-8 and not U+FFFD


def test_material_word_and_old_header_kept() -> None:
    rdm = read_rdm(static_rdm())
    rdm.materials[0].word8 = 0xFF8C8C8C
    rdm.header1_size = 0x30
    rdm.export_path = None
    rdm.header1_floats = None
    back = read_rdm(write_file(rdm))
    assert back.materials[0].word8 == 0xFF8C8C8C
    assert back.header1_size == 0x30 and back.export_path is None and back.header1_floats is None


def test_skinned_and_empty_skeleton() -> None:
    skinned = read_rdm(skinned_rdm())
    assert [joint.name for joint in skinned.skeletons[0].joints] == ["root", "child"]
    assert skinned.meshes[0].skeleton == 0
    assert read_rdm(empty_skeleton_rdm()).skeletons[0].joints == []


def test_utf8_fallback_for_non_latin1() -> None:
    mesh = _triangle(FORMAT_P4H_N4B_G4B_B4B_T2H, 24)
    mesh.materials = ["mat_€"]
    assert "mat_€".encode() in write_rdm(mesh)


def test_bad_file_raises() -> None:
    with pytest.raises(CRdmReadError):
        read_rdm(b"not an rdm at all, really")


def test_c4h_layout_round_trip() -> None:
    name = "P3f_N4b_G4b_B4b_T2f_T2f_C4h"
    elements = rdmlayout.parse(name)
    assert elements[-1].usage == 5 and elements[-1].type == 6 and elements[-1].count == 4
    assert rdmlayout.name_of(elements) == name
    assert rdmlayout.stride_of(elements) == 12 + 4 * 3 + 8 + 8 + 8


def test_known_has_117_formats() -> None:
    for name in (
        "P4h_N4b_T2h_C4b",
        "P3f_N4b_G4b_B4b_T2f_T2f_C4b",
        "P3f_N4b_G4b_B4b_T2f_T2f_C4h",
        "P3f_N4b_G4b_B4b_T2h_I4b_W4b",
    ):
        assert name in rdmlayout.KNOWN
        assert rdmlayout.name_of(rdmlayout.parse(name)) == name


def test_bad_layout_raises() -> None:
    with pytest.raises(rdmlayout.CLayoutError):
        rdmlayout.parse("C4h")
    with pytest.raises(rdmlayout.CLayoutError):
        rdmlayout.parse("P4h_W4h")


@pytest.mark.corpus
def test_corpus_byte_identical() -> None:
    """300 random game rdms, stratified over static, skinned, anim, cloth and plant, come back byte-identical."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("rdm_rt", REPO_ROOT / "tools" / "rdm_roundtrip_corpus.py")
    assert spec and spec.loader
    tool = importlib.util.module_from_spec(spec)
    import sys

    sys.modules[spec.name] = tool
    spec.loader.exec_module(tool)
    files = tool.list_rdms(Path(os.environ["ANNO117_GAME_DIR"]))
    outcomes = []
    for kind in tool.KINDS:
        outcomes += tool.run_sample(files, 60, random.Random(kind).randint(0, 10**6), {kind})
    bad = [o for o in outcomes if o.status != "identical"]
    assert len(outcomes) >= 250
    assert not bad, bad[:5]
