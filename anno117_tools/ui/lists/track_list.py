"""UIList of the tracks of the sequence picked in the Sequences list, one summary row per track (18 step 2)."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge.error_log import report_error
from ...bridge.feedback.feedback_nodes import child_nodes, node_int, sub_nodes
from ...bridge.feedback.sub_node import SubNode
from ...bridge.properties.list_selection import track_targets
from ...core.sequences.track_element import TYPE_NAMES

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50
TRACK = "SEQUENCE_Track"
TRACK_ELEMENT = "SEQUENCE_Track_TrackElement"
MAX_TARGETS = 2


def track_number(track: SubNode, position: int) -> int:
    """The track's ``TrackID``, else its position in the sequence."""
    value = node_int(track, "TrackID")
    return value if value is not None else position


def track_summary(nodes: list[SubNode], track: SubNode, position: int, targets: list[str]) -> str:
    """``"Track 3 · Animation · 0-2400 ms → work_push"``: element types, time span and what they point to."""
    elements = child_nodes(nodes, track.index, TRACK_ELEMENT)
    parts = [f"Track {track_number(track, position)}"]
    if not elements:
        return f"{parts[0]} · empty"
    kinds = []
    for element in elements:
        kind = node_int(element, "Type")
        name = TYPE_NAMES.get(kind, f"Type {kind}") if kind is not None else "Element"
        if name not in kinds:
            kinds.append(name)
    parts.append("/".join(kinds))
    starts = [v for v in (node_int(e, "StartTime") for e in elements) if v is not None]
    ends = [v for v in (node_int(e, "EndTime") for e in elements) if v is not None]
    if starts or ends:
        start = min(starts) if starts else "?"
        end = max(ends) if ends else "?"
        parts.append(f"{start}-{end} ms")
    text = " · ".join(parts)
    if targets:
        shown = ", ".join(targets[:MAX_TARGETS])
        extra = f" +{len(targets) - MAX_TARGETS}" if len(targets) > MAX_TARGETS else ""
        text += f" → {shown}{extra}"
    return text


def sequence_tracks(nodes: list[SubNode], sequence: int) -> list[SubNode]:
    """The tracks of the sequence at sub-element index ``sequence``, in order."""
    return child_nodes(nodes, sequence, TRACK)


class ANNO_UL_tracks(bpy.types.UIList):
    bl_idname = "ANNO_UL_tracks"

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
        """Draw the track summary."""
        try:
            nodes = sub_nodes(data.sub_elements)
            track = nodes[index]
            siblings = sequence_tracks(nodes, track.parent)
            position = next((i for i, t in enumerate(siblings) if t.index == index), 0)
            targets = [str(o.name) for o in track_targets(data.sub_elements, index)]
            layout.label(text=track_summary(nodes, track, position, targets), icon="SEQ_STRIP_DUPLICATE")
        except Exception:
            report_error("track row failed to draw", once=True, logger=log)
            layout.label(text="Track cannot be drawn", icon="ERROR")

    def filter_items(self, context: Any, data: Any, propname: str) -> tuple[list[int], list[int]]:
        """Keep the tracks of the sequence picked in the Sequences list."""
        items = getattr(data, propname)
        flags = [0] * len(items)
        try:
            from ..panels.sequences_panel import selected_sequence

            nodes = sub_nodes(items)
            sequences = [n for n in nodes if n.spec == "SEQUENCE" and n.parent == -1]
            sequence = selected_sequence(data.id_data, sequences)
            if sequence is not None:
                for track in sequence_tracks(nodes, sequence.index):
                    flags[track.index] = self.bitflag_filter_item
        except Exception:
            report_error("track list filter failed", once=True, logger=log)
        return flags, []


BPY_CLASSES = (ANNO_UL_tracks,)
