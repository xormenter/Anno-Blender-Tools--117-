"""P2 of design note 14 on real assets: switched bone links, colour, sway, State box help (needs ANNO117_GAME_DIR)."""

from __future__ import annotations

import math
import os
from collections.abc import Callable, Iterator
from pathlib import Path

import bpy
import pytest

from anno117_tools.bridge.animation.sway import apply_sway, clear_sway
from anno117_tools.bridge.mapping.bone_link import extract_bone_link, fnv1a32
from anno117_tools.bridge.mapping.condition_state import (
    BONELINK,
    TINT_KEY,
    animation_driven,
    apply_state,
    bit_setters,
    bit_users,
    condition_labels,
    element_objects,
    known_states,
    link_goal,
    sequences_showing,
    set_condition_label,
    signed,
    transformer_subs,
)
from anno117_tools.bridge.mapping.element_store import load_element
from anno117_tools.bridge.mapping.extract_context import ExtractContext
from anno117_tools.bridge.properties.field_access import get_scalar, set_scalar
from anno117_tools.bridge.services.import_service import ImportService
from anno117_tools.core.domain.element import Element
from anno117_tools.core.schema.field_spec import FieldKind
from anno117_tools.core.schema.schema_registry import SchemaRegistry

GFX = "data/base/graphics"
CHEESE = f"{GFX}/celtic/buildings/production/food/cheese/food_cheese.cfg"
WORKER = f"{GFX}/roman/units/inhabitants/production/worker_muscular_m_01/worker_muscular_m_01.cfg"
GRAPES = f"{GFX}/roman/buildings/production/field/grapes/modules/grapes_field_module_01x01_v2.cfg"
MOVERS = f"{GFX}/roman/units/inhabitants/production/object_movers_01/object_movers_02.cfg"
BIT5, BIT6 = 1 << 5, 1 << 6

pytestmark = pytest.mark.corpus

Importer = Callable[[str], bpy.types.Object]


@pytest.fixture
def importer() -> Iterator[Importer]:
    game = os.environ.get("ANNO117_GAME_DIR")
    if not game:
        pytest.skip("ANNO117_GAME_DIR unset")
    before = set(bpy.data.objects.keys())

    def load(rel: str) -> bpy.types.Object:
        if not (Path(game) / rel).is_file():
            pytest.skip(f"{rel} missing")
        return ImportService(bpy.context).import_now(Path(game) / rel)

    yield load
    for name in [n for n in bpy.data.objects.keys() if n not in before]:  # noqa: SIM118
        bpy.data.objects.remove(bpy.data.objects[name])


def _linked(root: bpy.types.Object) -> list[bpy.types.Object]:
    return [o for o in element_objects(root) if any(s.spec == BONELINK for s in transformer_subs(o.anno.element))]


def _copy_link(obj: bpy.types.Object, conditions: int, bone: str) -> None:
    """Add a second BONELINK to ``obj`` (no vanilla part has one): a copy of its link, other joint and bits."""
    data = obj.anno.element
    first = next(s for s in transformer_subs(data) if s.spec == BONELINK)
    new = data.sub_elements.add()
    for key in ("spec", "list_key", "parent", "order"):
        setattr(new, key, getattr(first, key))
    new.uid = first.uid + "_2"
    for field in first.fields:
        copy = new.fields.add()
        for prop in field.bl_rna.properties:
            if not prop.is_readonly:
                setattr(copy, prop.identifier, getattr(field, prop.identifier))
    set_scalar(new.fields, "Conditions", FieldKind.INT, conditions)
    set_scalar(new.fields, "BoneHash", FieldKind.INT, fnv1a32(bone.encode()))


def _element_of(obj: bpy.types.Object) -> Element:
    ctx = ExtractContext(registry=SchemaRegistry.load_default(), mappers=None, settings=None, depsgraph=None)  # type: ignore[arg-type]
    return load_element(obj.anno.element, ctx)


def test_real_bone_link_resolves_and_switches(importer: Importer, corpus_sample: Callable[..., list[str]]) -> None:
    root = importer(corpus_sample([WORKER], 1, 1)[0])
    parts = _linked(root)
    assert parts, "the worker holds a tool on a joint"
    part = parts[0]
    goal = link_goal(part, 0)
    assert goal is not None and part.parent is goal[0] and part.parent_bone == goal[1]
    armature, home = goal
    other = next(b.name for b in armature.data.bones if b.name != home)
    _copy_link(part, BIT5, other)
    before = tuple(part.matrix_basis.translation)
    root.anno.asset.active_conditions = BIT5
    assert part.parent_bone == other and part.parent_type == "BONE"
    root.anno.asset.active_conditions = 0
    assert part.parent_bone == home
    assert tuple(part.matrix_basis.translation) == pytest.approx(before, abs=1e-4)
    root.anno.asset.sequence_conditions = signed(BIT5)
    apply_state(root, playback=True)
    assert part.parent_bone == other
    root.anno.asset.sequence_conditions = 0
    apply_state(root, playback=True)
    assert part.parent_bone == home
    # the export keeps both links, whichever joint the part hangs on at that moment
    root.anno.asset.active_conditions = BIT5
    element = _element_of(part)
    assert extract_bone_link(part, element) is element


def test_cheese_state_help(importer: Importer) -> None:
    root = importer(CHEESE)
    masks, _used, named = known_states(root)
    assert BIT5 in masks and BIT6 in masks
    assert [n for _u, n, _m in named] == ["Sequence 100691457", "Sequence 251691777"]
    assert {m for _u, _n, m in named} == {BIT5, BIT6}
    assert [s.sequence_id for s in bit_setters(root, 5)] == [100691457]
    assert [s.sequence_id for s in bit_setters(root, 6)] == [251691777]
    users = bit_users(root, 6)
    assert users
    # a part whose VISIBILITY Conditions is 64 shows in the second sequence only
    only_work = [o for o in users if [s.sequence_id for s in sequences_showing(o)] == [251691777]]
    assert only_work, "some part is visible only while Common02 is on"
    # the viewport follows what the help claims
    root.anno.asset.sequence_conditions = signed(BIT5)
    apply_state(root, playback=True)
    assert all(o.hide_viewport for o in only_work)
    root.anno.asset.sequence_conditions = signed(BIT6)
    apply_state(root, playback=True)
    assert not any(o.hide_viewport for o in only_work)
    root.anno.asset.sequence_conditions = 0
    apply_state(root, playback=True)


def test_condition_labels(importer: Importer) -> None:
    root = importer(CHEESE)
    assert condition_labels(root) == {}
    set_condition_label(root, 5, " Open ")
    set_condition_label(root, 6, "Closed")
    assert condition_labels(root) == {5: "Open", 6: "Closed"}
    set_condition_label(root, 5, "")
    assert condition_labels(root) == {6: "Closed"}
    root.anno.asset.condition_labels = "not json"
    assert condition_labels(root) == {}


def test_color_winner_on_real_parts(importer: Importer, corpus_sample: Callable[..., list[str]]) -> None:
    root = importer(corpus_sample([CHEESE, GRAPES], 1, 2)[0])
    tinted = [o for o in element_objects(root) if o.get(TINT_KEY)]
    assert tinted, "the always-applying COLOR_TRANSFORMs tint their parts"
    assert all(len(tuple(o.color)) == 4 for o in tinted)
    expected = {o.name: tuple(o.color) for o in tinted}
    apply_state(root)
    assert {o.name: tuple(o.color) for o in tinted} == expected  # stable under re-applying


def test_sway_on_real_asset(importer: Importer) -> None:
    root = importer(MOVERS)
    swaying = []
    for obj in element_objects(root):
        for sub in transformer_subs(obj.anno.element):
            if sub.spec == "ANIMATION_TRANSFORM" and int(get_scalar(sub.fields, "Conditions", 0) or 0) == BIT6:
                swaying.append(obj)
    assert swaying, "the movers sway while Common02 is on"
    apply_sway(root, 0.25)
    assert all(tuple(o.delta_rotation_euler) == (0.0, 0.0, 0.0) for o in swaying)  # base state: no sway
    root.anno.asset.active_conditions = BIT6
    apply_sway(root, 0.13)
    moving = [o for o in swaying if any(abs(v) > 1e-9 for v in o.delta_rotation_euler)]
    assert moving and all(animation_driven(o) for o in moving)
    assert all(abs(v) <= math.radians(10) for o in swaying for v in o.delta_rotation_euler)
    clear_sway(root)
    assert all(tuple(o.delta_rotation_euler) == (0.0, 0.0, 0.0) for o in swaying)
