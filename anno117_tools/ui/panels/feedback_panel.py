"""ANNO_PT_feedback: read-only view of the feedback configs, GUID variations and steps (editor comes later, A2)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

import bpy

from ...bridge import kinds
from ...bridge.properties.field_access import find_field
from ...core.game_data.asset_index import AssetIndex
from ...core.game_data.sequence_catalog import SequenceCatalog, SequenceId
from ...core.infra.text_escape import unescape, unescape_text
from ...core.schema.field_spec import FieldKind
from ...core.validation.rules.guids import decode_guid_variations
from .catalog_access import catalogs
from .field_drawer import draw_element
from .panel_helpers import find_asset_root, panel_services

if TYPE_CHECKING:
    from bpy.types import Context, Object, UILayout

    from ...core.schema.schema_registry import SchemaRegistry

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50

STEP_TYPE_NAMES: dict[int, str] = {
    0: "Walk",
    1: "Play",
    2: "Wait",
    3: "Branch",
    4: "WalkSpline",
    6: "Show/hide",
    7: "Barrier",
    9: "Scale",
    10: "Turn",
    11: "WalkAround",
    12: "PlayOneOf",
}
STEP_DUMMY_KEYS: tuple[str, ...] = ("StartDummy", "TargetDummy", "CenterDummy", "TurnToDummy")
STEP_SEQUENCE_KEYS: tuple[str, ...] = ("WalkSequence", "TurnSequence", "m_IdleSequenceID")
WALK_TARGET_KEYS: dict[int, tuple[str, ...]] = {0: ("StartDummy", "TargetDummy"), 11: ("CenterDummy",)}
MAX_LISTED = 200


@dataclass(frozen=True, slots=True)
class SubNode:
    """One entry of the flattened ``sub_elements`` collection with its index."""

    index: int
    spec: str
    list_key: str
    parent: int
    data: Any  # AnnoSubElement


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
    """Name of a step type id (I5), ``Type N`` for unknown ones."""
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
    """``(guid, variation)`` pairs of a config, decoded from its ``GuidVariationList`` blob."""
    pairs: list[tuple[int, int]] = []
    for owner in descendants(nodes, config.index, "FC_AssetVariationList"):
        pairs.extend(decode_guid_variations(node_bytes(owner, "GuidVariationList")))
    return pairs


def config_steps(nodes: list[SubNode], config: SubNode) -> list[SubNode]:
    """All steps of a config (loops and branches included), in order."""
    return descendants(nodes, config.index, "FC_Step")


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


def find_feedback_group(obj: Object | None) -> Object | None:
    """The FEEDBACK_GROUP of the active object: itself, an ancestor, or a child of its asset."""
    current = obj
    for _ in range(256):
        if current is None:
            break
        if str(current.anno.kind) == kinds.FEEDBACK_GROUP:
            return current
        current = current.parent
    root = find_asset_root(obj)
    if root is not None:
        for child in root.children:
            if str(child.anno.kind) == kinds.FEEDBACK_GROUP:
                return child
    return None


def _draw_step(layout: UILayout, step: SubNode, nodes: list[SubNode], registry: SchemaRegistry, sequences: Any) -> None:
    type_name = step_type_name(node_int(step, "elementType"))
    targets = ", ".join(f"{key}: {name}" for key, name in step_dummy_targets(step))
    header, body = layout.panel(f"anno_fb_step_{step.data.uid}_{step.index}", default_closed=True)
    header.label(text=f"{type_name}  {targets}".strip())
    if body is None:
        return
    for key in STEP_SEQUENCE_KEYS:
        value = node_int(step, key)
        if value is not None:
            body.label(text=f"{key}: {sequence_label(sequences, value)}", icon="SEQUENCE")
    draw_element(body, step.data, registry.spec(step.spec), hidden=frozenset(), registry=registry, sub_index=step.index)


def draw_feedback(layout: UILayout, group: Object, context: Context) -> None:
    """Draw every config of ``group`` as a foldout with GUIDs and steps."""
    row = layout.row(align=True)
    row.operator("anno.dummies_to_ground", icon="SNAP_FACE")
    row.operator("anno.dummies_fix_adaptation", text="Fix Adaptation", icon="MOD_SMOOTH")
    nodes = sub_nodes(group.anno.element.sub_elements)
    configs = [n for n in nodes if n.spec == "FC_FeedbackConfig"]
    if not configs:
        layout.label(text="No feedback configs", icon="INFO")
        return
    cats = catalogs(context)
    registry = panel_services(context).registry
    for number, config in enumerate(configs):
        header, body = layout.panel(f"anno_fb_cfg_{group.name}_{number}", default_closed=number > 0)
        header.label(text=f"Config {number}: {config_summary(nodes, config)}")
        if body is None:
            continue
        pairs = config_guids(nodes, config)
        box = body.box()
        box.label(text="GUID variations")
        for guid, variation in pairs[:MAX_LISTED]:
            box.label(text=f"{guid_label(cats.assets, guid)}  variation {variation}", icon="OBJECT_DATA")
        steps = config_steps(nodes, config)
        box = body.box()
        box.label(text=f"Steps ({len(steps)})")
        for step in steps[:MAX_LISTED]:
            try:
                _draw_step(box, step, nodes, registry, cats.sequences)
            except Exception:
                log.exception("feedback step %s failed to draw", step.data.uid)
                box.label(text="Step cannot be drawn", icon="ERROR")
        try:
            draw_element(body, config.data, registry.spec(config.spec), hidden=frozenset(), registry=registry)
        except Exception:
            log.exception("feedback config %s failed to draw", config.data.uid)
            body.label(text="Config fields cannot be drawn", icon="ERROR")


class ANNO_PT_feedback(bpy.types.Panel):
    bl_idname = "ANNO_PT_feedback"
    bl_label = "Feedback"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno Asset"
    bl_order = 1
    bl_options: ClassVar[set[str]] = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Visible when the active object belongs to an asset with a Feedback group."""
        try:
            return find_feedback_group(getattr(context, "active_object", None)) is not None
        except Exception:
            log.exception("feedback panel poll failed")
            return False

    def draw(self, context: Any) -> None:
        """Draw the configs of the asset's feedback group."""
        layout = self.layout
        try:
            group = find_feedback_group(context.active_object)
            if group is not None:
                draw_feedback(layout, group, context)
        except Exception:
            log.exception("feedback panel failed to draw")
            layout.label(text="Feedback panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_feedback,)
