"""Feedback editor (16 §5, §8.3) on a group built from a small .fc and on empty groups."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import bpy
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mapping"))
import test_feedback_mappers as fm

from anno117_tools.bridge import kinds
from anno117_tools.bridge.feedback import feedback_editor as ed
from anno117_tools.bridge.feedback.feedback_nodes import (
    config_steps,
    loop_containers,
    node_int,
    step_rows,
    sub_nodes,
)

STEP_PARENTS = {"FC_Step": {"FC_ElementContainer", "FC_BranchPair"}}
PARENT_OF = {
    "FC_FeedbackDefinition": None,
    "FC_FeedbackConfig": "FC_FeedbackDefinition",
    "FC_AssetVariationList": "FC_FeedbackConfig",
    "FC_SequenceDefinition": "FC_FeedbackConfig",
    "FC_Loop": "FC_SequenceDefinition",
    "FC_DefaultState": "FC_Loop",
    "FC_ElementContainer": "FC_Loop",
    "FC_BranchItem": "FC_Step",
    "FC_BranchPair": "FC_BranchItem",
}


@pytest.fixture
def group() -> Iterator[bpy.types.Object]:
    obj = bpy.data.objects.new("fb_group", None)
    bpy.context.scene.collection.objects.link(obj)
    obj.anno.kind = kinds.FEEDBACK_GROUP
    yield obj
    bpy.data.objects.remove(obj)


def check(group: bpy.types.Object) -> None:
    subs = group.anno.element.sub_elements
    for i, s in enumerate(subs):
        p = int(s.parent)
        spec = str(s.spec)
        assert p == -1 or 0 <= p < i
        if spec == "FC_Step":
            assert str(subs[p].spec) in STEP_PARENTS[spec]
        else:
            want = PARENT_OF[spec]
            assert (p == -1) == (want is None)
            if want:
                assert str(subs[p].spec) == want


def arms(group: bpy.types.Object, branch: int) -> list[int]:
    subs = group.anno.element.sub_elements
    return [int(s.fields["pair1"].int_value) for s in subs if int(s.parent) == branch and s.spec == "FC_BranchItem"]


def kinds_of(group: bpy.types.Object, config: int) -> list[tuple[int, int]]:
    nodes = sub_nodes(group.anno.element.sub_elements)
    cont = loop_containers(nodes, nodes[config])[0]
    return [(node_int(n, "elementType") or 0, d) if n.spec == "FC_Step" else (-1, d) for n, d in step_rows(nodes, cont)]


def test_config_loop_step_lifecycle(group: bpy.types.Object) -> None:
    c0 = ed.add_config(group)
    c1 = ed.add_config(group)
    check(group)
    assert c1 > c0
    nodes = sub_nodes(group.anno.element.sub_elements)
    assert len(loop_containers(nodes, nodes[c0])) == 1
    l1 = ed.add_loop(group, c0)
    assert l1 > 0
    assert [str(n.list_key) for n in sub_nodes(group.anno.element.sub_elements) if n.spec == "FC_Loop"][:2] == [
        "Loop0",
        "Loop1",
    ]
    assert ed.add_loop(group, c0) > 0
    assert ed.add_loop(group, c0) == -1
    containers = loop_containers(
        sub_nodes(group.anno.element.sub_elements), sub_nodes(group.anno.element.sub_elements)[c0]
    )
    assert len(containers) == 3

    a = ed.add_step(group, None, 1, container=containers[0].index)
    b = ed.add_step(group, a, 0)
    c = ed.add_step(group, a, 2)  # inserted between a and b
    check(group)
    assert kinds_of(group, c0) == [(1, 0), (2, 0), (0, 0)]
    c = ed.move_step(group, c, 1)
    assert kinds_of(group, c0) == [(1, 0), (0, 0), (2, 0)]
    assert ed.move_step(group, c, 5) == c
    d = ed.duplicate_step(group, c)
    assert kinds_of(group, c0)[-2:] == [(2, 0), (2, 0)]
    ed.remove_step(group, d)
    assert b >= 0
    ed.remove_loop(group, l1)
    ed.remove_config(group, c0)
    check(group)
    nodes = sub_nodes(group.anno.element.sub_elements)
    assert sum(n.spec == "FC_FeedbackConfig" for n in nodes) == 1


def test_branch_arms_and_percent(group: bpy.types.Object) -> None:
    config = ed.add_config(group)
    nodes = sub_nodes(group.anno.element.sub_elements)
    container = loop_containers(nodes, nodes[config])[0].index
    branch = ed.add_step(group, None, 3, container=container)
    inner = ed.add_step(
        group, next(n.index for n in sub_nodes(group.anno.element.sub_elements) if n.spec == "FC_BranchItem"), 1
    )
    ed.add_step(group, inner, 7)
    after = ed.add_step(group, branch, 2)  # same depth as the branch, after the whole subtree
    check(group)
    assert arms(group, branch) == [50, 100]
    assert kinds_of(group, config) == [(3, 0), (-1, 1), (1, 2), (7, 2), (-1, 1), (2, 0)]
    assert after > inner
    new_arm = ed.add_branch_arm(group, branch)
    check(group)
    assert arms(group, branch)[-1] == 100 and len(arms(group, branch)) == 3
    assert arms(group, branch) == sorted(arms(group, branch))
    first = next(n.index for n in sub_nodes(group.anno.element.sub_elements) if n.spec == "FC_BranchItem")
    ed.set_arm_percent(group, first, 20)
    values = arms(group, branch)
    assert values[0] == 20 and values[-1] == 100 and values == sorted(values)
    ed.set_arm_percent(group, new_arm, 10)  # last arm: the one before gives way
    values = arms(group, branch)
    assert values[-1] == 100 and values[-2] == 90 and values[0] == 20
    # moving the arm carries its steps and its share
    moved = ed.move_step(group, first, 1)
    check(group)
    assert moved > first
    assert arms(group, branch) == [70, 90, 100]
    assert (
        len(
            config_steps(sub_nodes(group.anno.element.sub_elements), sub_nodes(group.anno.element.sub_elements)[config])
        )
        == 4
    )
    dup = ed.duplicate_step(group, moved)
    check(group)
    assert dup > moved and len(arms(group, branch)) == 4 and arms(group, branch)[-1] == 100
    ed.remove_step(group, dup)
    assert len(arms(group, branch)) == 3 and arms(group, branch)[-1] == 100
    check(group)


def test_duplicate_config_and_export(group: bpy.types.Object) -> None:
    for ctx in fm.new_ctx():
        fb, _doc = fm.build_fc(ctx, fm.fc_bytes())
        config = next(i for i, s in enumerate(fb.anno.element.sub_elements) if s.spec == "FC_FeedbackConfig")
        copy = ed.duplicate_config(fb, config)
        assert copy > config
        new = ed.add_config(fb)
        container = loop_containers(
            sub_nodes(fb.anno.element.sub_elements), sub_nodes(fb.anno.element.sub_elements)[new]
        )[0]
        ed.add_step(fb, None, 3, container=container.index)
        ed.add_step(fb, None, 0, container=container.index)
        check(fb)
        root = fm.extract_element(ctx, fb)
        configs = [e for e in fm.walk(root) if e.spec == "FC_FeedbackConfig"]
        assert len(configs) == 3
        steps = [e for e in fm.walk(configs[2]) if e.spec == "FC_Step"]
        assert [e.value("elementType") for e in steps] == [3, 0]
        assert len([e for e in fm.walk(configs[2]) if e.spec == "FC_BranchItem"]) == 2
        assert len([e for e in fm.walk(configs[1]) if e.spec == "FC_Step"]) == 1
