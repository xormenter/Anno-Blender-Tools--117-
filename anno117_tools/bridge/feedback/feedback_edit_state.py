"""The selection of the feedback editor (active config, loop, step) and the lookups its panel needs (16 §8.3)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ...core.infra.text_escape import unescape_text
from .. import kinds
from .feedback_nodes import BRANCH_ITEM, CONFIG, CONTAINER, LOOP, SEQUENCE_DEFINITION, STEP, child_nodes
from .sub_node import SubNode

if TYPE_CHECKING:
    from bpy.types import Object

TIME_KEYS: dict[int, tuple[str, ...]] = {
    1: ("MinPlayTime", "MaxPlayTime"),
    2: ("MinTime", "MaxTime"),
    6: ("TimeOffset",),
    7: ("TimeOffset",),
    12: ("MinPlayTime", "MaxPlayTime"),
}
SEQUENCE_KEYS: dict[int, str] = {
    0: "WalkSequence",
    1: "m_IdleSequenceID",
    4: "WalkSequence",
    10: "TurnSequence",
    11: "WalkSequence",
}
DUMMY_KEYS: dict[int, tuple[tuple[str, str], ...]] = {
    0: (("StartDummy", "From"), ("TargetDummy", "To")),
    10: (("TurnToDummy", "Face"),),
    11: (("CenterDummy", "Center"),),
}


@dataclass(frozen=True, slots=True)
class LoopView:
    """One loop of a config: its number (``Loop<number>``), its node and its step container."""

    number: int
    loop: SubNode
    container: SubNode | None


def edit_props(group: Any) -> Any:
    """The ``anno_feedback_edit`` property group of the feedback group object."""
    return group.anno_feedback_edit


def config_nodes(nodes: list[SubNode]) -> list[SubNode]:
    """All configs of the group."""
    return [n for n in nodes if n.spec == CONFIG]


def active_config(group: Any, nodes: list[SubNode]) -> SubNode | None:
    """The config picked in the list; the first one when the stored index points elsewhere."""
    configs = config_nodes(nodes)
    wanted = int(edit_props(group).config_index)
    return next((c for c in configs if c.index == wanted), configs[0] if configs else None)


def loop_views(nodes: list[SubNode], config: SubNode) -> list[LoopView]:
    """The loops of ``config`` ordered by number."""
    found: list[LoopView] = []
    for definition in child_nodes(nodes, config.index, SEQUENCE_DEFINITION):
        for loop in child_nodes(nodes, definition.index, LOOP):
            digits = loop.list_key.removeprefix("Loop")
            containers = child_nodes(nodes, loop.index, CONTAINER)
            number = int(digits) if digits.isdigit() else len(found)
            found.append(LoopView(number, loop, containers[0] if containers else None))
    return sorted(found, key=lambda v: v.number)


def active_loop(group: Any, nodes: list[SubNode], config: SubNode) -> LoopView | None:
    """The picked loop of ``config``; its first loop when the stored number does not exist."""
    views = loop_views(nodes, config)
    wanted = int(edit_props(group).loop_index)
    return next((v for v in views if v.number == wanted), views[0] if views else None)


def active_step(group: Any, nodes: list[SubNode]) -> SubNode | None:
    """The step or branch arm picked in the step list, None when nothing valid is picked."""
    index = int(edit_props(group).step_index)
    if 0 <= index < len(nodes) and nodes[index].spec in (STEP, BRANCH_ITEM):
        return nodes[index]
    return None


def select_step(group: Any, step_key: int) -> bool:
    """Make the step (or arm) at sub-element index ``step_key`` the picked one, with its config and loop."""
    from .feedback_nodes import sub_nodes

    nodes = sub_nodes(group.anno.element.sub_elements)
    if not 0 <= step_key < len(nodes) or nodes[step_key].spec not in (STEP, BRANCH_ITEM):
        return False
    config: SubNode | None = None
    loop_number: int | None = None
    node = nodes[step_key]
    for _ in range(len(nodes)):
        if node.spec == LOOP and loop_number is None:
            digits = node.list_key.removeprefix("Loop")
            loop_number = int(digits) if digits.isdigit() else 0
        if node.spec == CONFIG:
            config = node
            break
        if not 0 <= node.parent < len(nodes):
            break
        node = nodes[node.parent]
    if config is None:
        return False
    props = edit_props(group)
    props.config_index = config.index
    props.loop_index = min(max(loop_number or 0, 0), 2)
    props.step_index = step_key
    return True


def element_name(obj: Any) -> str:
    """The ``Name`` of a dummy or dummy group object, the object name as fallback."""
    item = obj.anno.element.fields.get("Name")
    return unescape_text(str(item.string_value)) if item is not None else unescape_text(str(obj.name))


def feedback_objects(group: Object, kind: str) -> list[Object]:
    """Every object of ``kind`` below ``group`` (dummies, dummy groups, splines), ordered by name."""
    found: list[Object] = []
    stack = list(group.children)
    while stack:
        child = stack.pop()
        if str(child.anno.kind) == kind:
            found.append(child)
        stack.extend(child.children)
    return sorted(found, key=lambda o: str(o.name))


def dummy_objects(group: Object) -> list[Object]:
    """The dummies of the asset below ``group``."""
    return feedback_objects(group, kinds.DUMMY)


def dummy_group_objects(group: Object) -> list[Object]:
    """The dummy groups of the asset below ``group``."""
    return feedback_objects(group, kinds.DUMMY_GROUP)
