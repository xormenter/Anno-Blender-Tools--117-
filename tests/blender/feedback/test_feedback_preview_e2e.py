"""End to end on a real building: import -> simulate -> actors built from the unit library and placed on dummies."""

from __future__ import annotations

import math
import os
from pathlib import Path

import bpy
import pytest
from mathutils import Matrix, Vector

from anno117_tools.bridge.feedback import actor_driver, feedback_model, feedback_services
from anno117_tools.bridge.feedback.feedback_nodes import find_feedback_group
from anno117_tools.bridge.services.import_service import ImportService

ASSET = "data/base/graphics/roman/buildings/institution/mini_institution_01/mini_institution_01.cfg"


@pytest.mark.corpus
def test_mini_institution_actors_walk_from_their_dummies(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    game = Path(os.environ["ANNO117_GAME_DIR"])
    monkeypatch.setenv("ANNO117_CACHE_DIR", str(tmp_path / "cache"))
    root = ImportService(bpy.context).import_now(game.joinpath(*ASSET.split("/")))
    group = find_feedback_group(root)
    assert group is not None

    configs = feedback_model.read_configs(group)
    dummies = feedback_model.read_dummies(group)
    assert configs and all(loop.start_dummy in dummies or loop.start_group for c in configs for loop in c.loops)

    root.anno_feedback_preview.animate = True  # off by default
    root.anno_feedback_preview.sequence_fallback = True  # off by default: the vigile has no exact sequence for these ids
    actor_driver.show(bpy.context, root, True)
    result = feedback_services.cached_result(root)
    assert result is not None and result.window > 10.0  # intro once, then the main loop: more than a fade-in
    starts = {d.position for d in dummies.values()}
    for timeline in result.timelines:
        assert timeline.unit_cfg.endswith(".cfg")
        assert timeline.segments[0].origin in starts  # starts on a dummy, not at the origin
        assert any(s.step_kind == 0 for s in timeline.segments) or len(timeline.segments) > 3

    # an actor standing on its start dummy looks where that dummy's front (+X) points. Facing from the rest-pose toes
    # (no clip involved) through the unit's own cfg transform and the actor's yaw.
    bpy.context.scene.frame_set(2)
    bpy.context.scene.frame_set(1)
    by_pos = {d.position: d for d in dummies.values()}
    for timeline in result.timelines:
        start = by_pos[timeline.segments[0].origin]
        dummy_obj = next(o for o in group.children_recursive if feedback_model._element_name(o) == start.name)
        front = (dummy_obj.matrix_world.to_3x3() @ Vector((1.0, 0.0, 0.0))).xy.normalized()
        prefix = f"Actor {timeline.config_key}.{timeline.actor}"
        holder = bpy.data.objects[prefix]
        arm = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o.name.startswith(prefix + " "))
        bones = arm.data.bones
        left = bones["l_toe_jnt"].head_local - bones["r_toe_jnt"].head_local  # armature space, rest pose
        to_world = Matrix.Rotation(holder.rotation_euler.z, 3, "Z") @ arm.matrix_basis.to_3x3()
        facing = (to_world @ left.cross(Vector((0.0, 0.0, 1.0)))).xy.normalized()
        assert facing.dot(front) > 0.99, (timeline.config_key, timeline.actor, tuple(facing), tuple(front))

    # one feedback track per actor (stacked tracks hold their last frame and freeze the unit), clips to the window end
    fps = bpy.context.scene.render.fps
    for arm in (o for o in bpy.data.objects if o.type == "ARMATURE" and o.name.startswith("Actor ")):
        tracks = [t for t in arm.animation_data.nla_tracks if t.name.startswith(actor_driver.TRACK)]
        assert len(tracks) == 1, arm.name
        assert max(st.frame_end for st in tracks[0].strips) >= result.window * fps * 0.9, arm.name

    collection = next(c for c in bpy.data.collections if c.name.startswith("Feedback Preview"))
    kinds_built = {o.type for o in collection.all_objects}
    assert {"ARMATURE", "MESH"} <= kinds_built  # real units, not arrow placeholders

    bpy.context.scene.frame_set(int(result.window * bpy.context.scene.render.fps / 2))
    moved = [o for o in collection.all_objects if o.type == "ARMATURE" and o.matrix_world.translation.length > 1e-3]
    assert moved and not all(math.isclose(o.hide_viewport, True) for o in moved)
