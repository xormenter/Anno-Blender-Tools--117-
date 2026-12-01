"""BONELINK, COLOR and sway follow the condition state (14 §3.2), on a synthetic skinned asset."""

from __future__ import annotations

import math
from dataclasses import replace

import bpy
import pytest
from asset_fixtures import orientation
from part_helpers import extract_ctx, update
from test_skinned import DIR, _asset, _model, ctx  # noqa: F401  (ctx is a fixture)

from anno117_tools.bridge.animation.animation_loader import scene_fps
from anno117_tools.bridge.animation.preview_driver import on_playback_stop, sway_seconds
from anno117_tools.bridge.animation.sway import apply_sway, clear_sway
from anno117_tools.bridge.mapping.asset_mapper import AssetMapper
from anno117_tools.bridge.mapping.bone_link import extract_bone_link, fnv1a32
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.condition_state import (
    TINT_KEY,
    animation_driven,
    apply_state,
    known_states,
    signed,
)
from anno117_tools.core.domain.element import ChildList, Element, ElementRef, FieldValue

BIT5 = 1 << 5
BIT6 = 1 << 6


def _link(uid: str, bone: bytes, conditions: int) -> Element:
    return Element(
        spec="BONELINK_TRANSFORM",
        uid=uid,
        fields=(
            FieldValue("ConfigType", "BONELINK_TRANSFORM"),
            FieldValue("Conditions", conditions),
            FieldValue("ModelID", ElementRef(target_uid="m0")),
            FieldValue("SkeletonID", 0),
            FieldValue("BoneHash", fnv1a32(bone)),
        ),
    )


def _color(uid: str, conditions: int, rgba: tuple[float, float, float, float]) -> Element:
    state = Element(
        spec="COLOR_TRANSFORM_State",
        uid=uid + "s",
        fields=(
            FieldValue("Color", rgba),
            FieldValue("Time", 0.0),
            FieldValue("Condition", 0),
            FieldValue("Multiply", 0),
        ),
    )
    fields = (FieldValue("ConfigType", "COLOR_TRANSFORM"), FieldValue("Conditions", conditions))
    return Element(spec="COLOR_TRANSFORM", uid=uid, fields=fields, lists=(ChildList("State", (state,)),))


def _sway(uid: str, conditions: int) -> Element:
    fields = (
        FieldValue("ConfigType", "ANIMATION_TRANSFORM"),
        FieldValue("Conditions", conditions),
        FieldValue("Rotation", (0.0, 0.0, 30.0)),
        FieldValue("RotationSpeed", 1.0),
    )
    return Element(spec="ANIMATION_TRANSFORM", uid=uid, fields=fields)


def _sword() -> Element:
    sword = _model("m1", "sword", f"{DIR}/part.rdm")
    extra = (
        _link("l0", b"arm_jnt", 0),
        _link("l1", b"root_jnt", BIT5),
        orientation("o1", (4.0, 5.0, 6.0), BIT5),
        _color("c1", BIT5, (0.2, 0.4, 0.6, 1.0)),
        _sway("w1", BIT5),
    )
    transformer = sword.lists[0]
    return replace(sword, lists=(ChildList("Transformer", (*transformer.items, *extra)),))


def _build(ctx: BuildContext) -> tuple[bpy.types.Object, bpy.types.Object]:  # noqa: F811
    hero = replace(_model("m0", "hero", f"{DIR}/skin_lod0.rdm"))
    root = AssetMapper().build_asset(_asset(hero, _sword()), ctx)
    ctx.resolve_refs()
    apply_state(root)
    update()
    sword = next(o for o in bpy.data.objects if o.name.startswith("sword"))
    return root, sword


def _local(sword: bpy.types.Object) -> tuple[float, ...]:
    return tuple(round(v, 4) for v in sword.matrix_basis.translation)


def test_state_switches_the_joint(ctx: BuildContext) -> None:  # noqa: F811
    root, sword = _build(ctx)
    assert sword.parent_bone == "arm_jnt" and _local(sword) == (1.0, 3.0, 2.0)
    root.anno.asset.active_conditions = BIT5
    update()
    assert sword.parent_bone == "root_jnt" and sword.parent_type == "BONE"
    assert _local(sword) == (4.0, 6.0, 5.0)  # the state's ORIENTATION, relative to the new joint
    root.anno.asset.active_conditions = 0
    update()
    assert sword.parent_bone == "arm_jnt" and _local(sword) == (1.0, 3.0, 2.0)


def test_playback_path_switches_the_joint(ctx: BuildContext) -> None:  # noqa: F811
    root, sword = _build(ctx)
    root.anno.asset.sequence_conditions = signed(BIT5)
    apply_state(root, playback=True)
    assert sword.parent_bone == "root_jnt" and _local(sword) == (4.0, 6.0, 5.0)
    root.anno.asset.sequence_conditions = 0
    apply_state(root, playback=True)
    assert sword.parent_bone == "arm_jnt" and _local(sword) == (1.0, 3.0, 2.0)


def test_extract_after_switch_keeps_every_link(ctx: BuildContext) -> None:  # noqa: F811
    root, _sword_obj = _build(ctx)
    source = _sword().items("Transformer")
    for state in (BIT5, 0, BIT5):
        root.anno.asset.active_conditions = state
        update()
        out = AssetMapper().extract_asset(root, extract_ctx(ctx))
        got = out.graphics.root.items("Config")[0].items("Models")[1].items("Transformer")
        hashes = [t.value("BoneHash") for t in got if t.spec == "BONELINK_TRANSFORM"]
        assert hashes == [fnv1a32(b"arm_jnt"), fnv1a32(b"root_jnt")]
        assert got[0] == source[0] and got[3] == source[3]  # the ORIENTATIONs are written back unchanged


def test_hand_picked_joint_goes_into_the_winning_link(ctx: BuildContext) -> None:  # noqa: F811
    root, sword = _build(ctx)
    arm = sword.parent
    element = _sword()
    assert extract_bone_link(sword, element) is element  # arm_jnt is link 0's joint: nothing to rewrite
    root.anno.asset.active_conditions = BIT5
    update()
    assert extract_bone_link(sword, element) is element  # root_jnt is link 1's joint
    other = replace(element, lists=(ChildList("Transformer", (_link("x0", b"nope", 0), _link("x1", b"nope2", BIT5))),))
    sword.parent_bone = "root_jnt"
    got = extract_bone_link(sword, other).items("Transformer")
    assert [t.value("BoneHash") for t in got] == [fnv1a32(b"nope"), fnv1a32(b"root_jnt")]  # BIT5 wins: link 1
    assert arm is not None


def test_color_winner_tints_the_viewport(ctx: BuildContext) -> None:  # noqa: F811
    root, sword = _build(ctx)
    assert TINT_KEY not in sword and tuple(sword.color) == (1.0, 1.0, 1.0, 1.0)
    root.anno.asset.active_conditions = BIT5
    update()
    assert tuple(round(c, 4) for c in sword.color) == (0.2, 0.4, 0.6, 1.0) and sword[TINT_KEY]
    root.anno.asset.active_conditions = 0
    update()
    assert tuple(sword.color) == (1.0, 1.0, 1.0, 1.0) and TINT_KEY not in sword
    out = AssetMapper().extract_asset(root, extract_ctx(ctx))
    got = out.graphics.root.items("Config")[0].items("Models")[1].items("Transformer")[4]
    assert got.spec == "COLOR_TRANSFORM" and got.items("State")[0].value("Color") == pytest.approx((0.2, 0.4, 0.6, 1.0))


def test_sway_is_a_delta_never_an_orientation(ctx: BuildContext) -> None:  # noqa: F811
    root, sword = _build(ctx)
    apply_sway(root, 0.25)
    assert tuple(sword.delta_rotation_euler) == (0.0, 0.0, 0.0) and not animation_driven(sword)
    root.anno.asset.active_conditions = BIT5
    update()
    apply_sway(root, 0.25)  # sin(2 pi * 0.25) = 1: the full amplitude
    assert sword.delta_rotation_euler[1] == pytest.approx(-math.radians(30.0))
    assert animation_driven(sword)
    apply_sway(root, 0.0)
    assert tuple(sword.delta_rotation_euler) == pytest.approx((0.0, 0.0, 0.0), abs=1e-9)
    apply_sway(root, 0.25)
    out = AssetMapper().extract_asset(root, extract_ctx(ctx))  # nothing of the sway is written back
    got = out.graphics.root.items("Config")[0].items("Models")[1].items("Transformer")
    assert got[3] == _sword().items("Transformer")[3]
    clear_sway(root)
    assert tuple(sword.delta_rotation_euler) == (0.0, 0.0, 0.0) and not animation_driven(sword)
    apply_sway(root, 0.25)
    root.anno.asset.active_conditions = 0
    update()
    apply_sway(root, 0.25)  # the sway entry no longer applies in the base state
    assert tuple(sword.delta_rotation_euler) == (0.0, 0.0, 0.0)


def test_oscillation_is_the_swing_angle(ctx: BuildContext, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    plain = _sway
    monkeypatch.setitem(
        globals(), "_sway", lambda uid, bits: plain(uid, bits).with_field(FieldValue("Oscillation", 7.0))
    )
    root, sword = _build(ctx)
    root.anno.asset.active_conditions = BIT5
    update()
    apply_sway(root, 0.25)
    assert sword.delta_rotation_euler[1] == pytest.approx(-math.radians(7.0))


def test_position_offset_moves_and_is_never_written(ctx: BuildContext, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    plain = _sway
    monkeypatch.setitem(
        globals(),
        "_sway",
        lambda uid, bits: (
            plain(uid, bits)
            .with_field(FieldValue("PositionOffset", (0.0, 0.5, 0.0)))
            .with_field(FieldValue("PositionSpeed", 1.0))
        ),
    )
    root, sword = _build(ctx)
    root.anno.asset.active_conditions = BIT5
    update()
    before = AssetMapper().extract_asset(root, extract_ctx(ctx))
    apply_sway(root, 0.25)
    assert sword.delta_location.length == pytest.approx(0.5)
    update()
    assert AssetMapper().extract_asset(root, extract_ctx(ctx)).graphics == before.graphics
    clear_sway(root)
    assert tuple(sword.delta_location) == (0.0, 0.0, 0.0)


def test_sway_time_continues_across_loops() -> None:
    scene = bpy.context.scene
    old = (scene.frame_start, scene.frame_end)
    scene.frame_start, scene.frame_end = 1, round(scene_fps(scene))  # a loop of about one second
    loop = scene.frame_end / scene_fps(scene)
    try:
        assert sway_seconds(scene, 0.0) == 0.0
        assert sway_seconds(scene, loop * 0.9) == pytest.approx(loop * 0.9)
        assert sway_seconds(scene, 0.1) == pytest.approx(loop + 0.1)
        assert sway_seconds(scene, 0.05) == pytest.approx(loop + 0.05)  # a small step back is not a loop
    finally:
        on_playback_stop(scene)
        scene.frame_start, scene.frame_end = old
    assert sway_seconds(scene, 0.0) == 0.0
    on_playback_stop(scene)


def test_known_states_lists_sequences(ctx: BuildContext) -> None:  # noqa: F811
    root, _sword_obj = _build(ctx)
    sequences, transformers, named = known_states(root)
    assert sequences == () and BIT5 in transformers and named == ()


def test_sway_turns_about_the_parts_own_axes(ctx: BuildContext) -> None:  # noqa: F811
    from mathutils import Euler, Matrix

    root, sword = _build(ctx)
    root.anno.asset.active_conditions = BIT5
    update()
    sword.rotation_euler = (0.3, 0.0, math.pi / 2)  # a part that is turned in its joint's frame
    base = Matrix(sword.matrix_basis).to_3x3()
    apply_sway(root, 0.25)  # full amplitude: 30 degrees about the Anno z axis = Blender -y
    expected = base @ Euler((0.0, -math.radians(30.0), 0.0), "XYZ").to_matrix()
    got = Matrix(sword.matrix_basis).to_3x3()
    assert all(abs(got[i][j] - expected[i][j]) < 1e-5 for i in range(3) for j in range(3))
    clear_sway(root)
