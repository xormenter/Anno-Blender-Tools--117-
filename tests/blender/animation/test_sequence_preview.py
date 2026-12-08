"""Sequence and clip preview on a real asset (14 §5 tests): needs ANNO117_GAME_DIR."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import bpy
import pytest
from mathutils import Matrix, Vector

from anno117_tools.bridge.animation.animation_loader import DURATION, load_clip, scene_fps
from anno117_tools.bridge.animation.preview_driver import (
    TRACK,
    has_preview,
    on_frame,
    plan_of,
    play_clip,
    start_sequence,
    stop_sequence,
)
from anno117_tools.bridge.animation.sequence_rows import asset_sequences, model_clips
from anno117_tools.bridge.mapping.condition_state import effective_conditions, transformer_subs
from anno117_tools.bridge.services.import_service import ImportService
from anno117_tools.bridge.services.project_service import ProjectService
from tools.dev_paths import anno_toolbox_dir

CHEESE = "data/base/graphics/celtic/buildings/production/food/cheese/food_cheese.cfg"

pytestmark = pytest.mark.corpus


@pytest.fixture
def cheese() -> Iterator[bpy.types.Object]:
    root, before = _import(CHEESE)
    yield root
    stop_sequence(root)
    for name in [n for n in bpy.data.objects.keys() if n not in before]:  # noqa: SIM118
        bpy.data.objects.remove(bpy.data.objects[name])


def _armatures(root: bpy.types.Object) -> list[bpy.types.Object]:
    return [o for o in root.children_recursive if o.type == "ARMATURE"]


def _fields_snapshot(root: bpy.types.Object) -> list[tuple[str, ...]]:
    out = []
    for obj in root.children_recursive:
        for sub in transformer_subs(obj.anno.element):
            out.append(tuple(f"{f.name}={f.int_value}/{tuple(f.vector_value)}/{f.float_value}" for f in sub.fields))
    return out


def test_sequences_are_read(cheese: bpy.types.Object) -> None:
    sequences = asset_sequences(cheese)
    assert [s.sequence_id for s in sequences] == [100691457, 251691777]
    assert [s.state_mask() for s in sequences] == [32, 64]
    assert all(s.uid for s in sequences)
    assert len(sequences[0].animated_targets()) == 2


def test_clip_action_poses_bones(cheese: bpy.types.Object) -> None:
    arm = _armatures(cheese)[0]
    fs = ProjectService(bpy.context).file_system()
    fps = scene_fps(bpy.context.scene)
    action = load_clip(arm, 0, fs, fps)
    assert float(action[DURATION]) > 0.5
    assert load_clip(arm, 0, fs, fps) is action  # cached
    play_clip(arm, 0, fs)
    assert has_preview(arm)
    scene = bpy.context.scene
    scene.frame_set(1 + round(float(action[DURATION]) * fps / 3))
    posed = sum(1 for b in arm.pose.bones if any(abs(v) > 1e-4 for v in (b.matrix_basis - Matrix.Identity(4)).col[0]))
    assert posed > 5
    # the pose stays near the bind pose overall: root bone height sane (no exploded skeleton)
    heads = [(arm.matrix_world @ b.head).length for b in arm.pose.bones]
    rest = [(arm.matrix_world @ b.bone.head_local).length for b in arm.pose.bones]
    assert max(abs(h - r) for h, r in zip(heads, rest, strict=True)) < 2.0


def test_sequence_preview_layers_bits(cheese: bpy.types.Object) -> None:
    fs = ProjectService(bpy.context).file_system()
    cheese.anno.asset.active_conditions = 1  # a user bit that must survive
    snapshot = _fields_snapshot(cheese)
    first, second = asset_sequences(cheese)
    problems = start_sequence(cheese, first.uid, fs)
    assert problems == []
    assert effective_conditions(cheese) == 32 | 1
    plan = plan_of(cheese)
    assert plan is not None and abs(plan.cycle - 9.333) < 1e-3 and len(plan.clips) == 2
    for arm in _armatures(cheese):
        assert any(t.name.startswith(TRACK) and len(t.strips) for t in arm.animation_data.nla_tracks)
    scene = bpy.context.scene
    for frame in (5, 40, 100):
        scene.frame_set(frame)
        on_frame(scene)
    start_sequence(cheese, second.uid, fs)
    assert effective_conditions(cheese) == 64 | 1
    stop_sequence(cheese)
    assert effective_conditions(cheese) == 1
    assert cheese.anno.asset.active_sequence_uid == ""
    assert not any(has_preview(a) for a in _armatures(cheese))
    assert not [m for m in scene.timeline_markers if m.name.startswith("anno:")]
    assert _fields_snapshot(cheese) == snapshot  # preview never wrote into the transformers


def test_model_clips_listed(cheese: bpy.types.Object) -> None:
    arm = _armatures(cheese)[0]
    clips = model_clips(arm)
    assert len(clips) == 2 and clips[0][1] == 1.5


def test_pose_matches_toolbox_rig(cheese: bpy.types.Object) -> None:
    import sys

    toolbox = anno_toolbox_dir()
    if toolbox is None or not (toolbox / "src" / "annotoolbox").is_dir():
        pytest.skip("anno-toolbox checkout not configured (ANNO117_TOOLBOX_DIR or anno_toolbox in local_paths.toml)")
    src = toolbox / "src"
    sys.path.insert(0, str(src))
    from annotoolbox.formats.rdmread import read_rdm  # type: ignore[import-not-found]
    from annotoolbox.models.skinning import CRig  # type: ignore[import-not-found]

    arm = next(a for a in _armatures(cheese) if model_clips(a)[1][1] == 1.0)
    fs = ProjectService(bpy.context).file_system()
    from anno117_tools.core.vfs.path_resolver import model_path_candidates

    model_file = str(next(f for f in arm.anno.element.fields if f.name == "FileName").string_value)
    mesh_path = next(p for p in model_path_candidates(model_file) if fs.exists(p))
    clip_path = next(p for p in model_path_candidates(model_clips(arm)[1][0]) if fs.exists(p))
    rig = CRig(read_rdm(fs.read(mesh_path)).skeletons[0])
    anim = read_rdm(fs.read(clip_path)).animations[0]
    play_clip(arm, 1, fs)
    fps = scene_fps(bpy.context.scene)
    for frame in (1, 12, 30):
        bpy.context.scene.frame_set(frame)
        world = rig.world(anim, (frame - 1) / fps)
        for k, joint in enumerate(rig.m_joints):
            bone = arm.pose.bones.get(joint.name)
            if bone is None:
                continue
            x, y, z = world[k][:3, 3]
            assert (bone.head - Vector((x, z, y))).length < 2e-3, (frame, joint.name)


SAMPLE = (
    "data/base/graphics/roman/buildings/production/coast/sardines/coast_sardines_boat_animated.cfg",
    "data/base/graphics/roman_celtic/buildings/production/food/bread/food_bread_mixer.cfg",
    "data/base/graphics/roman_celtic/buildings/production/ingredient/flour/ingredient_flour_rotate.cfg",
    "data/base/graphics/celtic/environment/third_party_feedback/residents/field_worker_01.cfg",
    "data/base/graphics/celtic/environment/third_party_feedback/residents/hammering_walking_dockworker_straight_01.cfg",
)


@pytest.mark.parametrize("path", SAMPLE)
def test_sample_assets_preview(path: str, light_skip) -> None:
    if path != SAMPLE[0]:
        light_skip()
    root, before = _import(path)
    try:
        fs = ProjectService(bpy.context).file_system()
        snapshot = _fields_snapshot(root)
        report = []
        for sequence in asset_sequences(root):
            problems = start_sequence(root, sequence.uid, fs)
            plan = plan_of(root)
            report.append((sequence.sequence_id, len(plan.clips) if plan else -1, problems))
            scene = bpy.context.scene
            for frame in (scene.frame_start, (scene.frame_start + scene.frame_end) // 2, scene.frame_end):
                scene.frame_set(frame)
            assert plan is not None
            assert not [p for p in problems if "not found" in p], problems
        arms = [o for o in root.children_recursive if o.type == "ARMATURE" and model_clips(o)]
        for arm in arms[:2]:
            for position in range(len(model_clips(arm))):
                play_clip(arm, position, fs)
        stop_sequence(root)
        assert _fields_snapshot(root) == snapshot
    finally:
        stop_sequence(root)
        for name in [n for n in bpy.data.objects.keys() if n not in before]:  # noqa: SIM118
            bpy.data.objects.remove(bpy.data.objects[name])


def test_state_box_and_animations_panel_draw(cheese: bpy.types.Object) -> None:
    import sys
    from types import SimpleNamespace

    sys.path.insert(0, str(Path(__file__).parents[1] / "ui"))
    from test_feedback_panels import Stub

    from anno117_tools.bridge.properties.list_selection import is_clip
    from anno117_tools.core.game_data.condition_catalog import ConditionCatalog
    from anno117_tools.ui.lists.clip_list import ANNO_UL_clips
    from anno117_tools.ui.panels.animations_panel import ANNO_PT_animations
    from anno117_tools.ui.panels.sequences_panel import draw_playback
    from anno117_tools.ui.panels.state_panel import draw_condition_state

    first = asset_sequences(cheese)[0]
    start_sequence(cheese, first.uid, ProjectService(bpy.context).file_system())
    layout = Stub()
    draw_condition_state(layout, cheese, ConditionCatalog.fallback(), None, bpy.context)
    texts = layout.texts()
    assert "None (static)" not in texts and "None (Static)" not in texts  # Sequences is the only picker
    assert any(t.startswith("Playing: ") and "Common01" in t for t in texts)
    assert "Stop" not in texts  # playback lives at the top of Sequences
    layout = Stub()
    draw_playback(layout, cheese, bpy.context)
    texts = layout.texts()
    assert "Stop" in texts and any(t.endswith("2 clips") for t in texts)
    assert any(t.startswith("Playing sets: ") and "Common01" in t for t in texts)
    arm = _armatures(cheese)[0]
    assert ANNO_PT_animations.poll(SimpleNamespace(active_object=arm))
    assert ANNO_PT_animations.poll(SimpleNamespace(active_object=cheese))  # any part of an asset with clips
    panel = SimpleNamespace(layout=Stub())
    ANNO_PT_animations.draw(panel, SimpleNamespace(active_object=arm, scene=bpy.context.scene))
    lists = [kw for name, kw in panel.layout.calls if name == "template_list"]
    assert len(lists) == 1 and lists[0]["rows"] == 6
    subs = arm.anno.element.sub_elements
    texts = []
    for index, sub in enumerate(subs):
        if is_clip(sub):
            row = Stub()
            ANNO_UL_clips.draw_item(None, bpy.context, row, arm.anno.element, sub, 0, arm.anno.model, "", index)
            texts += row.texts()
    assert any("work_push_twohands_loop_01" in t and "x1.5" in t for t in texts)


WORKERS = (
    "data/base/graphics/celtic/units/inhabitants/production/field_worker/field_worker_shovel_lean_m_01.cfg",
    "data/base/graphics/roman/units/inhabitants/production/polygon_field_worker/polygon_field_worker_lean_m_01.cfg",
)
GRAPES = "data/base/graphics/roman/buildings/production/field/grapes/modules/grapes_field_module_01x01_v2.cfg"


def _import(path: str) -> tuple[bpy.types.Object, set[str]]:
    """Import a game asset; skips when ANNO117_GAME_DIR is unset or the asset is missing."""
    game = os.environ.get("ANNO117_GAME_DIR")
    if not game or not (Path(game) / path).is_file():
        pytest.skip(f"{path} not available")
    before = set(bpy.data.objects.keys())
    return ImportService(bpy.context).import_now(Path(game) / path), before


def _remove(root: bpy.types.Object, before: set[str]) -> None:
    stop_sequence(root)
    for name in [n for n in bpy.data.objects.keys() if n not in before]:  # noqa: SIM118
        if name in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[name])


def _posed(arm: bpy.types.Object) -> int:
    return sum(
        1 for b in arm.pose.bones if (b.matrix_basis.translation.length > 1e-4 or abs(b.matrix_basis[0][0] - 1) > 1e-4)
    )


@pytest.mark.parametrize("path", WORKERS)
def test_worker_sequences_animate(path: str, light_skip) -> None:
    if path != WORKERS[0]:
        light_skip()
    root, before = _import(path)
    try:
        fs = ProjectService(bpy.context).file_system()
        sequences = asset_sequences(root)
        assert sequences
        played = 0
        for sequence in sequences[:8]:
            problems = start_sequence(root, sequence.uid, fs)
            plan = plan_of(root)
            assert plan is not None
            if not plan.clips:
                continue
            target = bpy.data.objects[plan.clips[0][0]]
            bpy.context.scene.frame_set(1 + round(plan.cycle * scene_fps(bpy.context.scene) / 3))
            assert _posed(target) > 5, (sequence.sequence_id, problems)
            played += 1
        assert played
    finally:
        _remove(root, before)


def test_realized_worker_subfiles_follow_building() -> None:
    from anno117_tools.bridge import kinds
    from anno117_tools.ui.operators.edit_subfile import _realize_one

    root, before = _import(GRAPES)
    try:
        fs = ProjectService(bpy.context).file_system()
        (sequence,) = asset_sequences(root)
        start_sequence(root, sequence.uid, fs)
        files = [o for o in root.children_recursive if o.anno.kind == kinds.FILE and o.instance_type == "COLLECTION"]
        workers = [f for f in files if "field_worker" in f.anno.element.uid + f.name]
        assert workers, "the grapes field should contain worker sub-files"
        for file_obj in files:
            _realize_one(bpy.context, file_obj)
        subs = [o for o in root.children_recursive if o.get("anno117_realized") and o.anno.kind == kinds.ASSET]
        playing = [s for s in subs if s.anno.asset.active_sequence_uid]
        assert playing, "no realized worker plays its sequence"
        bpy.context.scene.frame_set(20)
        for sub in playing:
            arms = [a for a in sub.children_recursive if a.type == "ARMATURE" and has_preview(a)]
            assert arms and all(_posed(a) > 5 for a in arms), sub.name
        stop_sequence(root)
        assert not any(s.anno.asset.active_sequence_uid for s in subs)
    finally:
        _remove(root, before)


MUSCULAR = "data/base/graphics/celtic/units/inhabitants/production/worker_muscular_m_01/worker_muscular_m_01.cfg"


def test_realized_props_stay_hidden_by_their_file() -> None:
    from anno117_tools.bridge import kinds
    from anno117_tools.ui.operators.edit_subfile import _realize_one

    root, before = _import(MUSCULAR)
    try:
        files = [o for o in root.children_recursive if o.anno.kind == kinds.FILE and o.instance_type == "COLLECTION"]
        for file_obj in files:
            _realize_one(bpy.context, file_obj)
        start_sequence(root, asset_sequences(root)[0].uid, ProjectService(bpy.context).file_system())
        bpy.context.scene.frame_set(10)
        hidden_files = [f for f in files if f.anno.condition_hidden]
        assert hidden_files, "no prop is hidden by its conditions"
        leaked = [
            o.name for f in hidden_files for o in f.children_recursive if o.type == "MESH" and not o.hide_viewport
        ]
        assert not leaked, leaked[:5]
    finally:
        _remove(root, before)


def test_bone_linked_props_follow_their_joint() -> None:
    """A bone-linked prop's ORIENTATION is relative to its joint, posed or at rest."""
    from mathutils import Matrix

    from anno117_tools.bridge.mapping.condition_state import _bound, _transform_of
    from anno117_tools.core.geometry.coordinate_system import transform_to_blender_matrix

    root, before = _import(MUSCULAR)
    try:
        props = [o for o in root.children_recursive if o.parent_type == "BONE" and _bound(o) is not None]
        assert props

        def check() -> None:
            for prop in props:  # a hidden object is not evaluated
                prop.hide_viewport = False
            bpy.context.view_layer.update()
            for prop in props:
                joint = prop.parent.matrix_world @ prop.parent.pose.bones[prop.parent_bone].matrix
                want = joint @ Matrix(transform_to_blender_matrix(_transform_of(_bound(prop))).tolist())
                assert (
                    max(
                        abs(a - b)
                        for ra, rb in zip(prop.matrix_world, want, strict=True)
                        for a, b in zip(ra, rb, strict=True)
                    )
                    < 1e-4
                )

        check()
        start_sequence(root, asset_sequences(root)[0].uid, ProjectService(bpy.context).file_system())
        bpy.context.scene.frame_set(25)
        check()
    finally:
        _remove(root, before)
