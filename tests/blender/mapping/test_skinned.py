"""Skinned MODEL -> armature + mesh child, BONELINK parenting (T28)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

import bpy
import numpy as np
import pytest
from asset_fixtures import make_asset, orientation
from model_helpers import make_ctx
from part_helpers import extract_ctx, update

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping.asset_mapper import AssetMapper
from anno117_tools.bridge.mapping.bone_link import extract_bone_link, fnv1a32
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.core.domain.asset_document import ModelAsset
from anno117_tools.core.domain.element import ChildList, Element, ElementRef, FieldValue
from anno117_tools.core.geometry.rdm_mesh_writer import write_rdm_mesh
from anno117_tools.core.geometry.vertex_format import VertexFormat
from anno117_tools.core.geometry.vertex_welder import weld
from anno117_tools.vendor.annotoolbox_formats.rdmread import SJoint, SSkeleton, read_rdm
from anno117_tools.vendor.annotoolbox_formats.rdmwrite import SRdmMeshData, SRdmSubmesh, write_rdm
from tests.core.geometry._mesh_helpers import cube_corners

DIR = "data/base/test/rdm"
FMT = VertexFormat.parse("P4h_N4b_G4b_B4b_T2h_I4b_W4b")


def skinned_rdm() -> bytes:
    c = cube_corners()
    c.vertex_joints = np.tile(np.array([0, 1, 0, 0], np.uint8), (8, 1))
    c.vertex_weights = np.tile(np.array([0.75, 0.25, 0, 0], np.float32), (8, 1))
    first = write_rdm_mesh(weld(c, FMT), FMT, 1, None)
    src = read_rdm(first).meshes[0]
    sk = SSkeleton(
        [
            SJoint("root_jnt", (0, 0, 0), (0, 0, 0, 1), None, (0, 0, 0), (1, 1, 1)),
            SJoint("arm_jnt", (0, -1, 0), (0, 0, 0, 1), 0, (0, 0, 0), (1, 1, 1)),
        ],
        7,
    )
    data = SRdmMeshData(
        "m",
        src.vertices,
        src.stride,
        src.elements,
        src.indices,
        ["mat"],
        [SRdmSubmesh(0, len(src.indices), 0)],
        src.bbox,
        skeleton=0,
        bones_per_vertex=2,
    )
    return write_rdm(data, skeletons=[sk])


def _static_rdm() -> bytes:
    fmt = VertexFormat.parse("P4h_N4b_G4b_B4b_T2h")
    return write_rdm_mesh(weld(cube_corners(), fmt), fmt, 1, None)


def _model(uid: str, name: str, file: str, extra: tuple[Element, ...] = ()) -> Element:
    transformer = ChildList("Transformer", (orientation(uid + "t", (1.0, 2.0, 3.0)), *extra))
    return Element(
        spec="MODEL",
        uid=uid,
        fields=(FieldValue("ConfigType", "MODEL"), FieldValue("Name", name), FieldValue("FileName", file)),
        lists=(transformer,),
        order=("ConfigType", "Name", "FileName", "Transformer"),
    )


def _bonelink(bone: bytes = b"arm_jnt", index: int = 0) -> Element:
    return Element(
        spec="BONELINK_TRANSFORM",
        uid="bl",
        fields=(
            FieldValue("ConfigType", "BONELINK_TRANSFORM"),
            FieldValue("Conditions", 0),
            FieldValue("ModelID", ElementRef(unresolved_index=index)),
            FieldValue("SkeletonID", 0),
            FieldValue("BoneHash", fnv1a32(bone)),
        ),
        order=("ConfigType", "Conditions", "ModelID", "SkeletonID", "BoneHash"),
    )


def _asset(*models: Element) -> ModelAsset:
    asset = make_asset()
    main = asset.graphics.root.items("Config")[0]
    main = replace(main, lists=(ChildList("Models", models),), order=("ConfigType", "Mass", "~0", "Models"))
    cfg = asset.graphics.root.with_items("Config", (main,))
    return replace(asset, graphics=replace(asset.graphics, root=cfg))


@pytest.fixture
def ctx() -> Iterator[BuildContext]:
    build = make_ctx({f"{DIR}/skin_lod0.rdm": skinned_rdm(), f"{DIR}/part.rdm": _static_rdm()})
    yield build
    build.remove_created()
    bpy.data.collections.remove(build.collection)


def _models(out: ModelAsset) -> tuple[Element, ...]:
    return out.graphics.root.items("Config")[0].items("Models")


def test_fnv1a32_known_values() -> None:
    assert fnv1a32(b"") == 0x811C9DC5
    assert fnv1a32(b"a") == 0xE40C292C
    assert fnv1a32(b"foobar") == 0xBF9CF968


def test_armature_structure(ctx: BuildContext) -> None:
    root = AssetMapper().build_asset(_asset(_model("m0", "hero", f"{DIR}/skin_lod0.rdm")), ctx)
    update()
    arm = next(o for o in root.children if o.anno.kind == kinds.MODEL)
    assert arm.type == "ARMATURE" and arm.anno.model.skinned and len(arm.anno.model.lods) == 1
    assert [b.name for b in arm.data.bones] == ["root_jnt", "arm_jnt"]
    assert arm.data.bones["arm_jnt"].parent.name == "root_jnt"
    assert len(arm.data.bones["arm_jnt"]["anno_bind"]) == 7
    mesh = next(c for c in arm.children if c.type == "MESH")
    assert mesh.anno.kind == kinds.NONE and mesh.anno.list_key == ""
    assert [m.type for m in mesh.modifiers] == ["ARMATURE"] and mesh.modifiers[0].object == arm
    assert sorted(g.name for g in mesh.vertex_groups) == ["arm_jnt", "root_jnt"]


def test_extract_equals_source(ctx: BuildContext) -> None:
    model = _model("m0", "hero", f"{DIR}/skin_lod0.rdm")
    root = AssetMapper().build_asset(_asset(model), ctx)
    update()
    ex = extract_ctx(ctx)
    out = AssetMapper().extract_asset(root, ex)
    assert not ex.mesh_exports and not ex.issues
    got = _models(out)[0]
    assert got.fields == model.fields and got.items("Transformer") == model.items("Transformer")


def test_bone_linked_part(ctx: BuildContext) -> None:
    link = _bonelink()
    part = _model("m1", "sword", f"{DIR}/part.rdm", (link,))
    asset = _asset(_model("m0", "hero", f"{DIR}/skin_lod0.rdm"), part)
    root = AssetMapper().build_asset(asset, ctx)
    update()
    arm = next(o for o in root.children if o.type == "ARMATURE")
    sword = next(o for o in bpy.data.objects if o.name.startswith("sword"))
    assert sword.parent == arm and sword.parent_type == "BONE" and sword.parent_bone == "arm_jnt"
    ex = extract_ctx(ctx)
    out = AssetMapper().extract_asset(root, ex)
    models = _models(out)
    assert [m.value("Name") for m in models] == ["hero", "sword"]
    got = models[1].items("Transformer")
    assert got[0] == part.items("Transformer")[0]
    assert got[1].value("BoneHash") == link.value("BoneHash")
    assert got[1].field("ModelID") is not None and not ex.issues


def test_unknown_bone_keeps_hash(ctx: BuildContext) -> None:
    part = _model("m1", "sword", f"{DIR}/part.rdm", (_bonelink(b"nope_jnt"),))
    root = AssetMapper().build_asset(_asset(_model("m0", "hero", f"{DIR}/skin_lod0.rdm"), part), ctx)
    sword = next(o for o in bpy.data.objects if o.name.startswith("sword"))
    assert sword.parent == root and sword.parent_type == "OBJECT"
    assert [i.code for i in ctx.issues] == ["bonelink.unknown_bone"]
    out = AssetMapper().extract_asset(root, extract_ctx(ctx))
    assert _models(out)[1].items("Transformer")[1].value("BoneHash") == fnv1a32(b"nope_jnt")


def test_extract_bone_link_writes_hash_from_parent_bone(ctx: BuildContext) -> None:
    root = AssetMapper().build_asset(_asset(_model("m0", "hero", f"{DIR}/skin_lod0.rdm")), ctx)
    arm = next(o for o in root.children if o.type == "ARMATURE")
    empty = bpy.data.objects.new("e", None)
    ctx.link(empty)
    empty.parent, empty.parent_type, empty.parent_bone = arm, "BONE", "root_jnt"
    element = _model("m1", "x", "a.rdm", (_bonelink(b"arm_jnt"),))
    new = extract_bone_link(empty, element)
    assert new.items("Transformer")[1].value("BoneHash") == fnv1a32(b"root_jnt")
    assert extract_bone_link(arm, element) is element


def _skin_mesh(ctx: BuildContext):
    root = AssetMapper().build_asset(_asset(_model("m0", "hero", f"{DIR}/skin_lod0.rdm")), ctx)
    arm = next(o for o in root.children if o.type == "ARMATURE")
    return root, next(c for c in arm.children if c.type == "MESH")


def test_skinned_edit_exports_with_weights(ctx: BuildContext) -> None:
    root, mesh = _skin_mesh(ctx)
    for v in mesh.data.vertices:
        v.co.z *= 2.0
    update()
    ex = extract_ctx(ctx)
    AssetMapper().extract_asset(root, ex)
    assert not [i for i in ex.issues if i.severity.name == "ERROR"]
    (export,) = ex.mesh_exports
    a = export.arrays
    assert a.joint_indices is not None and a.joint_weights is not None
    assert set(a.joint_indices[:, 0].tolist()) == {0} and set(a.joint_indices[:, 1].tolist()) == {1}
    assert np.allclose(a.joint_weights[0], [0.75, 0.25, 0, 0], atol=0.01)
    data = write_rdm_mesh(a, VertexFormat.parse(export.vertex_format), 1, None)
    assert read_rdm(data).meshes[0] is not None


def test_skinned_weight_edit_detected(ctx: BuildContext) -> None:
    root, mesh = _skin_mesh(ctx)
    mesh.vertex_groups["arm_jnt"].add([0], 1.0, "REPLACE")
    update()
    ex = extract_ctx(ctx)
    AssetMapper().extract_asset(root, ex)
    assert len(ex.mesh_exports) == 1


def test_unskinned_model_stays_mesh(ctx: BuildContext) -> None:
    root = AssetMapper().build_asset(_asset(_model("m0", "plain", f"{DIR}/part.rdm")), ctx)
    obj = next(o for o in root.children if o.anno.kind == kinds.MODEL)
    assert obj.type == "MESH"
