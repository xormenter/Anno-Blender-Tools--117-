"""ANNO_PT_sequences: read-only view of the asset's cfg sequences, tracks and track elements."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge import kinds
from ...bridge.properties.field_access import find_field
from ...core.sequences.track_element import TYPE_NAMES
from .catalog_access import catalogs
from .feedback_panel import MAX_LISTED, SubNode, child_nodes, node_int, sequence_label, sub_nodes
from .field_drawer import draw_element
from .panel_helpers import draw_operator, find_asset_root, panel_services

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50


def target_name(element: SubNode) -> str:
    """Name of the object a track element points to (``ModelID``), or a note for a dangling / missing one."""
    item = find_field(element.data.fields, "ModelID")
    if item is None:
        return ""
    if item.ref_object is not None:
        return str(item.ref_object.name)
    if item.ref_unresolved:
        return f"dangling #{int(item.ref_unresolved_index)}"
    return "none"


def element_summary(element: SubNode) -> str:
    """``"Type n  start-end ms  -> target"`` of one track element."""
    kind = node_int(element, "Type")
    start, end = node_int(element, "StartTime"), node_int(element, "EndTime")
    parts = [TYPE_NAMES.get(kind, f"Type {kind}") if kind is not None else "Element"]
    if start is not None or end is not None:
        parts.append(f"{start if start is not None else '?'}-{end if end is not None else '?'}")
    target = target_name(element)
    if target:
        parts.append(f"-> {target}")
    return "  ".join(parts)


def sequence_summary(nodes: list[SubNode], sequence: SubNode, sequences: Any) -> str:
    """Header text of a sequence: its id label and the track count."""
    value = node_int(sequence, "SequenceID")
    label = "no id" if value is None else sequence_label(sequences, value)
    return f"{label} · {len(child_nodes(nodes, sequence.index, 'SEQUENCE_Track'))} tracks"


def selected_sequence(root: Any, sequence_nodes: list[SubNode]) -> SubNode | None:
    """The sequence picked in the list; the first one when the stored index points elsewhere."""
    index = int(root.anno.asset.active_sequence_index)
    return next((n for n in sequence_nodes if n.index == index), sequence_nodes[0] if sequence_nodes else None)


def _row_text(nodes: list[SubNode], sequence: SubNode, sequences: Any) -> str:
    return sequence_summary(nodes, sequence, sequences)


class ANNO_UL_sequences(bpy.types.UIList):
    bl_idname = "ANNO_UL_sequences"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.use_filter_show = True

    def draw_item(
        self,
        context: Any,
        layout: Any,
        data: Any,
        item: Any,
        icon: int,
        active_data: Any,
        active_propname: str,
        index: int,
    ) -> None:
        """Draw ``<sequence label> · n tracks`` and a play / pause button."""
        try:
            nodes = sub_nodes(data.sub_elements)
            node = nodes[index]
            row = layout.row(align=True)
            row.label(text=_row_text(nodes, node, catalogs(context).sequences))
            shown = str(active_data.id_data.anno.asset.active_sequence_uid) == str(item.uid)
            draw_operator(
                row,
                "anno.show_sequence",
                text="",
                icon="PAUSE" if shown else "PLAY",
                depress=shown,
                uid="" if shown else str(item.uid),
            )
        except Exception:
            log.exception("sequence row failed to draw")
            layout.label(text="Sequence cannot be drawn", icon="ERROR")

    def filter_items(self, context: Any, data: Any, propname: str) -> tuple[list[int], list[int]]:
        """Keep the top-level SEQUENCE elements whose row text contains the filter text."""
        items = getattr(data, propname)
        flags = [0] * len(items)
        try:
            nodes = sub_nodes(items)
            sequences = catalogs(context).sequences
            needle = str(self.filter_name).lower().strip("*")
            for node in nodes:
                if (
                    node.spec == "SEQUENCE"
                    and node.parent == -1
                    and needle in _row_text(nodes, node, sequences).lower()
                ):
                    flags[node.index] = self.bitflag_filter_item
        except Exception:
            log.exception("sequence list filter failed")
        return flags, []


def draw_sequences(layout: Any, root: Any, context: Any) -> None:
    """Draw the sequence list of the asset root, then the tracks and track elements of the picked sequence."""
    nodes = sub_nodes(root.anno.element.sub_elements)
    sequence_nodes = [n for n in nodes if n.spec == "SEQUENCE" and n.parent == -1]
    if not sequence_nodes:
        layout.label(text="No sequences", icon="INFO")
        return
    layout.template_list(
        "ANNO_UL_sequences", "", root.anno.element, "sub_elements", root.anno.asset, "active_sequence_index", rows=10
    )
    sequence = selected_sequence(root, sequence_nodes)
    if sequence is None:
        return
    registry = panel_services(context).registry
    try:
        draw_element(
            layout,
            sequence.data,
            registry.spec(sequence.spec),
            hidden=frozenset(),
            registry=registry,
            sub_index=sequence.index,
        )
        for number, track in enumerate(child_nodes(nodes, sequence.index, "SEQUENCE_Track")[:MAX_LISTED]):
            box = layout.box()
            box.label(text=f"Track {node_int(track, 'TrackID') if node_int(track, 'TrackID') is not None else number}")
            for element in child_nodes(nodes, track.index, "SEQUENCE_Track_TrackElement")[:MAX_LISTED]:
                box.label(text=element_summary(element), icon="DOT")
    except Exception:
        log.exception("sequence %s failed to draw", sequence.data.uid)
        layout.label(text="Sequence cannot be drawn", icon="ERROR")


class ANNO_PT_sequences(bpy.types.Panel):
    bl_idname = "ANNO_PT_sequences"
    bl_label = "Sequences"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno Preview"
    bl_order = 0

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Visible when the active object belongs to an asset."""
        try:
            obj = getattr(context, "active_object", None)
            return obj is not None and str(obj.anno.kind) != kinds.NONE and find_asset_root(obj) is not None
        except Exception:
            log.exception("sequences panel poll failed")
            return False

    def draw(self, context: Any) -> None:
        """Draw the sequences of the asset."""
        layout = self.layout
        try:
            root = find_asset_root(context.active_object)
            if root is not None:
                draw_sequences(layout, root, context)
        except Exception:
            log.exception("sequences panel failed to draw")
            layout.label(text="Sequences panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_UL_sequences, ANNO_PT_sequences)
