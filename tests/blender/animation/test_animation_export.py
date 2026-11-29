"""New animations: sampler round trip, "Add as Anno animation", rest-pose extraction guard."""

from __future__ import annotations

from collections.abc import Iterator

import bpy
import numpy as np
import pytest
from mathutils import Vector

from anno117_tools.bridge import kinds
from anno117_tools.bridge.animation.action_builder import build_action
from anno117_tools.bridge.animation.action_sampler import sample_action
from anno117_tools.bridge.animation.new_clips import ACTION_LINK, add_animation, clip_files
from anno117_tools.bridge.animation.sequence_rows import model_clips
from anno117_tools.bridge.mesh.rest_pose import rest_pose
from anno117_tools.core.geometry.animation_clip import AnimationClip
from anno117_tools.core.geometry.rdm_mesh_reader import read_rdm_animations


@pytest.fixture
def rig() -> Iterator[bpy.types.Object]:
    data = bpy.data.armatures.new("rig_data")
    obj = bpy.data.objects.new("rig", data)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    root = data.edit_bones.new("root")
    root.head, root.tail = Vector((0, 0, 0)), Vector((0, 0, 1))
    child = data.edit_bones.new("child")
    child.head, child.tail = Vector((0, 0, 1)), Vector((0.5, 0, 1.5))
    child.parent = root
    bpy.ops.object.mode_set(mode="OBJECT")
    yield obj
    bpy.data.objects.remove(obj)


def _clip() -> AnimationClip:
    t = np.array([0.0, 2 / 15, 4 / 15])
    q1 = np.array([[0, 0, 0, 1.0], [0.0, 0.0, 0.3826834, 0.9238795], [0.0, 0.0, 0.7071068, 0.7071068]])
    p1 = np.array([[0, 0, 0.0], [0.1, 0.2, 0.0], [0.0, 0.4, 0.0]])
    q2 = np.array([[0, 0, 0, 1.0], [0.1950903, 0, 0, 0.9807853], [0.3826834, 0, 0, 0.9238795]])
    p2 = np.array([[0, 0, 1.0], [0, 0.1, 1.0], [0, 0.2, 1.0]])
    return AnimationClip("c", 4 / 15, 15, (("root", t, q1, p1), ("child", t, q2, p2)))


def test_sample_inverts_build(rig: bpy.types.Object) -> None:
    clip = _clip()
    action, _ = build_action(clip, rig, 30.0, "round")
    back = sample_action(action, rig, 30.0, "c")
    assert abs(back.duration - clip.duration) < 1e-6
    for (name, _t, r, p), (bname, bt, br, bp) in zip(clip.tracks, back.tracks, strict=True):
        assert name == bname
        for i, t in enumerate(_t):  # compare at the original key times
            j = int(np.argmin(np.abs(bt - t)))
            assert abs(bt[j] - t) < 1e-6
            assert abs(float(np.dot(r[i], br[j]))) > 1 - 1e-5
            assert np.allclose(p[i], bp[j], atol=1e-5)


def test_add_animation_and_export(rig: bpy.types.Object) -> None:
    rig.anno.kind = kinds.MODEL
    action, _ = build_action(_clip(), rig, bpy.context.scene.render.fps, "My Walk")
    sub = add_animation(rig, action)
    assert add_animation(rig, action) == sub
    assert sub.spec == "ANIMATION" and sub.list_key == "Animations" and sub[ACTION_LINK] == action.name
    clips = model_clips(rig)
    assert len(clips) == 1 and clips[0][0].endswith("anim/rig_My_Walk.rdm")
    files = clip_files(rig, bpy.context.scene)
    assert len(files) == 1
    path, data = files[0]
    assert path.text.endswith("anim/rig_My_Walk.rdm")
    read = read_rdm_animations(data)
    assert len(read) == 1 and {t[0] for t in read[0].tracks} == {"root", "child"}
    bpy.data.actions.remove(action)
    with pytest.raises(ValueError):
        clip_files(rig, bpy.context.scene)


def test_rest_pose_restores_setting(rig: bpy.types.Object) -> None:
    rig.data.pose_position = "POSE"
    cube = bpy.data.objects.new("m", bpy.data.meshes.new("m"))
    bpy.context.scene.collection.objects.link(cube)
    mod = cube.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    with rest_pose(cube) as changed:
        assert changed and rig.data.pose_position == "REST"
    assert rig.data.pose_position == "POSE"
    bpy.data.objects.remove(cube)
