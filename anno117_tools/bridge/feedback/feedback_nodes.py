"""Read helpers for the flat ``sub_elements`` of a FEEDBACK_GROUP (configs, loops, steps)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ...core.game_data.asset_index import AssetIndex
from ...core.game_data.sequence_catalog import SequenceCatalog, SequenceId
from ...core.infra.text_escape import unescape, unescape_text
from ...core.schema.field_spec import FieldKind
from ...core.validation.rules.guids import decode_guid_variations
from .. import kinds
from ..properties.field_access import find_field
from .sub_node import SubNode

if TYPE_CHECKING:
    from bpy.types import Object

CONFIG = "FC_FeedbackConfig"
SEQUENCE_DEFINITION = "FC_SequenceDefinition"
LOOP = "FC_Loop"
CONTAINER = "FC_ElementContainer"
STEP = "FC_Step"
BRANCH_ITEM = "FC_BranchItem"
BRANCH_PAIR = "FC_BranchPair"

STEP_TYPE_NAMES: dict[int, str] = {
    0: "Walk",
    1: "Idle",
    2: "Wait",
    3: "Branch",
    4: "FollowSpline",
    6: "Fade",
    7: "Barrier",
    9: "RandomScale",
    10: "Turn",
    11: "RandomWalk",
    12: "TimedSequence",
}
STEP_DUMMY_KEYS: tuple[str, ...] = ("StartDummy", "TargetDummy", "CenterDummy", "TurnToDummy")
WALK_TARGET_KEYS: dict[int, tuple[str, ...]] = {0: ("StartDummy", "TargetDummy"), 11: ("CenterDummy",)}
_MAX_ASCENT = 256


GUID_VARIATION = "FC_AssetVariationList_AssetVariations_GuidVariation"


def sub_nodes(subs: Any) -> list[SubNode]:
    """Wrap a ``sub_elements`` collection."""
    return [SubNode(i, str(s.spec), str(s.list_key), int(s.parent), s) for i, s in enumerate(subs)]


def child_nodes(nodes: list[SubNode], parent: int, spec: str | None = None) -> list[SubNode]:
    """Direct children of ``parent`` (optionally of one spec)."""
    return [n for n in nodes if n.parent == parent and (spec is None or n.spec == spec)]


def descendants(nodes: list[SubNode], root: int, spec: str | None = None) -> list[SubNode]:
    """All descendants of ``root`` in collection order (parents come before children), optionally of one spec."""
    inside = {root}
    found: list[SubNode] = []
    for node in nodes:
        if node.parent in inside:
            inside.add(node.index)
            if spec is None or node.spec == spec:
                found.append(node)
    return found


def node_int(node: SubNode, key: str) -> int | None:
    """Integer value of field ``key`` of ``node``, None when absent."""
    item = find_field(node.data.fields, key)
    if item is None:
        return None
    return int(item.string_value) if item.int_as_text else int(item.int_value)


def node_text(node: SubNode, key: str) -> str:
    """Text value of field ``key`` (unescaped), empty when absent."""
    item = find_field(node.data.fields, key)
    return "" if item is None else unescape_text(str(item.string_value))


def node_bytes(node: SubNode, key: str) -> bytes:
    """Bytes of the BINARY field ``key``, empty when absent."""
    item = find_field(node.data.fields, key)
    if item is None or FieldKind(item.kind) is not FieldKind.BINARY:
        return b""
    return unescape(str(item.string_value))


def step_type_name(value: int | None) -> str:
    """Name of a step type id (16 §1.2), ``Type N`` for unknown ones."""
    if value is None:
        return "Step"
    return STEP_TYPE_NAMES.get(value, f"Type {value}")


def step_dummy_targets(step: SubNode) -> list[tuple[str, str]]:
    """``(field, dummy name)`` pairs of the dummies the step points to."""
    found = []
    for key in STEP_DUMMY_KEYS:
        name = node_text(step, key)
        if name:
            found.append((key, name))
    return found


def sequence_label(catalog: SequenceCatalog | None, value: int) -> str:
    """Readable label of a sequence id; the plain number without a catalog."""
    if catalog is None:
        return str(value)
    return catalog.label(SequenceId(value))


def guid_label(index: AssetIndex | None, guid: int) -> str:
    """``"<name> (GUID n)"``; unknown GUIDs are flagged, the bare id is shown without an index."""
    if index is None:
        return f"GUID {guid}"
    name = index.name(guid)
    return f"{name} (GUID {guid})" if name else f"unknown (GUID {guid})"


def config_guids(nodes: list[SubNode], config: SubNode) -> list[tuple[int, int]]:
    """``(guid, variation)`` pairs of a config: from its ``GuidVariationList`` blob, or, in files that spell the list
    out (the cattle market), from the ``AssetVariations/GuidVariation`` nodes and their ``pair1`` / ``pair2``."""
    pairs: list[tuple[int, int]] = []
    for owner in descendants(nodes, config.index, "FC_AssetVariationList"):
        pairs.extend(decode_guid_variations(node_bytes(owner, "GuidVariationList")))
        for item in descendants(nodes, owner.index, GUID_VARIATION):
            guid = node_int(item, "pair1")
            if guid:
                pairs.append((guid, node_int(item, "pair2") or 0))
    return pairs


def config_steps(nodes: list[SubNode], config: SubNode) -> list[SubNode]:
    """All steps of a config (loops and branches included), in order."""
    return descendants(nodes, config.index, STEP)


def walked_dummies(steps: list[SubNode]) -> set[str]:
    """Names of the dummies the walk steps go to."""
    names: set[str] = set()
    for step in steps:
        step_type = node_int(step, "elementType")
        for key in WALK_TARGET_KEYS.get(-1 if step_type is None else step_type, ()):
            name = node_text(step, key)
            if name:
                names.add(name)
    return names


def config_summary(nodes: list[SubNode], config: SubNode) -> str:
    """``"N GUIDs . M steps . walks K dummies"``."""
    steps = config_steps(nodes, config)
    return f"{len(config_guids(nodes, config))} GUIDs · {len(steps)} steps · walks {len(walked_dummies(steps))} dummies"


def loop_containers(nodes: list[SubNode], config: SubNode) -> list[SubNode]:
    """The step containers of the loops of ``config``, in loop order (Loop0, Loop1, ...)."""
    found: list[SubNode] = []
    for definition in child_nodes(nodes, config.index, SEQUENCE_DEFINITION):
        for loop in child_nodes(nodes, definition.index, LOOP):
            found.extend(child_nodes(nodes, loop.index, CONTAINER))
    return found


def step_rows(nodes: list[SubNode], container: SubNode) -> list[tuple[SubNode, int]]:
    """Depth-first ``(node, depth)`` rows of the steps below ``container``.

    Rows are FC_Step nodes and FC_BranchItem nodes (the arms of a Branch, depth + 1); the steps inside an arm are one
    level deeper than the arm. Collection order is depth first, so one pass suffices.
    """
    depth = {container.index: -1}
    rows: list[tuple[SubNode, int]] = []
    for node in descendants(nodes, container.index):
        parent_depth = depth[node.parent]
        if node.spec == BRANCH_PAIR:
            depth[node.index] = parent_depth  # the arm row stands for its pair
            continue
        depth[node.index] = parent_depth + 1
        if node.spec in (STEP, BRANCH_ITEM):
            rows.append((node, parent_depth + 1))
    return rows


def find_feedback_group(obj: Object | None) -> Object | None:
    """The FEEDBACK_GROUP of the active object: itself, an ancestor, or a child of its asset."""
    current = obj
    root: Object | None = None
    for _ in range(_MAX_ASCENT):
        if current is None:
            break
        kind = str(current.anno.kind)
        if kind == kinds.FEEDBACK_GROUP:
            return current
        if kind == kinds.ASSET and root is None:
            root = current
        current = current.parent
    if root is not None:
        for child in root.children:
            if str(child.anno.kind) == kinds.FEEDBACK_GROUP:
                return child
    return None
