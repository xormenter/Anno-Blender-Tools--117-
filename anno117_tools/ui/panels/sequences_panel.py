"""ANNO_PT_sequences: playback, the asset's cfg sequences and the picked sequence's fields; tracks are a sub-panel."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge import kinds
from ...bridge.animation.preview_driver import plan_of
from ...bridge.animation.sequence_rows import clip_name, model_clips, sequence_by_uid
from ...bridge.error_log import report_error
from ...bridge.feedback.feedback_nodes import child_nodes, node_int, sequence_label, sub_nodes
from ...bridge.feedback.sub_node import SubNode
from ...bridge.mapping.condition_state import unsigned
from ...bridge.properties.field_access import find_field
from ...core.sequences.track_element import ANIMATION, SOUND, TYPE_NAMES
from ..lists.track_list import sequence_tracks
from .catalog_access import catalogs
from .catalog_widgets import draw_catalogs
from .field_drawer import draw_element
from .panel_helpers import draw_operator, find_asset_root, panel_services

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50
MAX_LISTED = 200


def target_name(element: SubNode) -> str:
    """Name of the object a track element points to (``ModelID`` / ``ParticleID``), or a dangling / missing note."""
    item = find_field(element.data.fields, "ModelID") or find_field(element.data.fields, "ParticleID")
    if item is None:
        return ""
    if item.ref_object is not None:
        return str(item.ref_object.name)
    if item.ref_unresolved:
        return f"dangling #{int(item.ref_unresolved_index)}"
    return "none"


PARTICLE_PLACE = "Anno > Element > Particle"


def particle_target(element: SubNode) -> str | None:
    """Name of the particle effect object a track element's ``ParticleID`` points to, None without one."""
    item = find_field(element.data.fields, "ParticleID")
    if item is None or item.ref_object is None:
        return None
    return str(item.ref_object.name)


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


def selected_track(root: Any, tracks: list[SubNode]) -> SubNode | None:
    """The track picked in the Tracks list; the first one when the stored index points elsewhere."""
    index = int(root.anno.asset.active_track_index)
    return next((t for t in tracks if t.index == index), tracks[0] if tracks else None)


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
            report_error("sequence row failed to draw", once=True, logger=log)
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
            report_error("sequence list filter failed", once=True, logger=log)
        return flags, []


def clip_label(element: SubNode) -> str:
    """``"n: name  (folder)"`` of the clip an Animation element plays (its model's clip ``AnimationID``), or a note."""
    item = find_field(element.data.fields, "ModelID")
    model = item.ref_object if item is not None else None
    if model is None:
        return "Animation: set ModelID first"
    clips = model_clips(model)
    position = node_int(element, "AnimationID") or 0
    if 0 <= position < len(clips):
        return f"{position}: {clip_name(clips[position][0])}"
    return f"{model.name}: no clip {position}"


def sound_label(element: SubNode, audio: Any) -> str:
    """Name of the sound a Sound element's ``GUID`` refers to, or a prompt / note when there is none."""
    guid = node_int(element, "GUID")
    if not guid:
        return "Search Sound..."
    name = None if audio is None else audio.name(guid)
    if audio is None:
        return f"Sound: {guid}"
    return f"Sound: {name or f'unknown ({guid})'}"


def _draw_track(box: Any, nodes: list[SubNode], track: SubNode, number: int, registry: Any, audio: Any) -> None:
    """The picked track's add-element buttons, then each of its elements with its editor."""
    head = box.row(align=True)
    value = node_int(track, "TrackID")
    head.label(text=f"Track {value if value is not None else number}")
    for kind, name in TYPE_NAMES.items():
        draw_operator(head, "anno.sequence_element_add", text=name, icon="ADD", index=track.index, kind=str(kind))
    for element in child_nodes(nodes, track.index, "SEQUENCE_Track_TrackElement")[:MAX_LISTED]:
        sub = box.box()
        row = sub.row(align=True)
        row.label(text=element_summary(element), icon="DOT")
        effect = particle_target(element)
        if effect is not None:  # jump to the effect's Particle panel (Anno tab)
            draw_operator(
                row, "anno.show_element", text="", icon="PARTICLES", name=effect, tab="Anno", where=PARTICLE_PLACE
            )
        draw_operator(row, "anno.sequence_element_duplicate", text="", icon="DUPLICATE", index=element.index)
        draw_operator(row, "anno.sequence_element_remove", text="", icon="X", index=element.index)
        hidden: frozenset[str] = frozenset()
        if node_int(element, "Type") == ANIMATION:
            hidden = frozenset({"AnimationID"})  # picked by name instead of typed as a number
            text = clip_label(element)
            draw_operator(sub, "anno.pick_animation", text=text, icon="ACTION", sub_index=element.index)
        elif node_int(element, "Type") == SOUND:
            text = sound_label(element, audio)
            draw_operator(sub, "anno.pick_sound", text=text, icon="VIEWZOOM", sub_index=element.index)
        draw_element(
            sub,
            element.data,
            registry.spec(element.spec),
            hidden=hidden,
            registry=registry,
            sub_index=element.index,
        )


def playing_text(root: Any, conditions: Any) -> str:
    """``"Playing sets: Work"``: the condition bits the previewed sequence switches on; empty when it sets none."""
    sequence = sequence_by_uid(root, str(root.anno.asset.active_sequence_uid))
    if sequence is None:
        return ""
    names = [name for _bit, name in conditions.bits(unsigned(sequence.state_mask()))]
    return f"Playing sets: {', '.join(names)}" if names else ""


def draw_playback(layout: Any, root: Any, context: Any) -> None:
    """Play / Pause, Stop and All assets for the previewed sequence, its length and the bits it sets."""
    sequence = sequence_by_uid(root, str(root.anno.asset.active_sequence_uid))
    if sequence is None:
        layout.label(text="Press Play on a sequence to preview it", icon="INFO")
        return
    row = layout.row(align=True)
    screen = getattr(context, "screen", None)
    playing = screen is not None and screen.is_animation_playing
    draw_operator(
        row, "screen.animation_play", text="Pause" if playing else "Play", icon="PAUSE" if playing else "PLAY"
    )
    draw_operator(row, "anno.show_sequence", text="Stop", icon="SNAP_FACE", uid="")
    draw_operator(row, "anno.sequence_on_all_assets", text="All Assets", icon="WORLD", sequence_id=sequence.sequence_id)
    plan = plan_of(root)
    if plan is not None:
        loop = "loops" if plan.looped else "once"
        clips = len(plan.clips)
        layout.label(text=f"{plan.cycle:.1f} s, {loop}, {clips} clip{'s' if clips != 1 else ''}", icon="TIME")
    text = playing_text(root, panel_services(context).conditions)
    if text:
        layout.label(text=text, icon="MODIFIER")


def draw_sequences(layout: Any, root: Any, context: Any) -> None:
    """Draw the sequence list of the asset root with its edit buttons, then the picked sequence's fields."""
    nodes = sub_nodes(root.anno.element.sub_elements)
    sequence_nodes = [n for n in nodes if n.spec == "SEQUENCE" and n.parent == -1]
    sequence = selected_sequence(root, sequence_nodes)
    index = sequence.index if sequence is not None else -1
    if not sequence_nodes:
        layout.label(text="No sequences", icon="INFO")
        draw_operator(layout, "anno.sequence_add", text="Add Sequence", icon="ADD")
        return
    row = layout.row()
    row.template_list(
        "ANNO_UL_sequences", "", root.anno.element, "sub_elements", root.anno.asset, "active_sequence_index", rows=10
    )
    side = row.column(align=True)
    draw_operator(side, "anno.sequence_add", text="", icon="ADD")
    draw_operator(side, "anno.sequence_duplicate", text="", icon="DUPLICATE", index=index)
    draw_operator(side, "anno.sequence_remove", text="", icon="REMOVE", index=index)
    draw_operator(layout, "anno.sequence_refresh_preview", text="Refresh Preview", icon="FILE_REFRESH")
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
    except Exception:
        log.exception("sequence %s failed to draw", sequence.data.uid)
        layout.label(text="Sequence cannot be drawn", icon="ERROR")


def draw_picked_tracks(layout: Any, root: Any, context: Any) -> None:
    """The tracks of the sequence picked in the Sequences list (the Tracks sub-panel)."""
    nodes = sub_nodes(root.anno.element.sub_elements)
    sequence = selected_sequence(root, [n for n in nodes if n.spec == "SEQUENCE" and n.parent == -1])
    if sequence is None:
        layout.label(text="No sequences", icon="INFO")
        return
    try:
        draw_tracks(layout, root, nodes, sequence, context)
    except Exception:
        log.exception("tracks of sequence %s failed to draw", sequence.data.uid)
        layout.label(text="Tracks cannot be drawn", icon="ERROR")


def draw_tracks(layout: Any, root: Any, nodes: list[SubNode], sequence: SubNode, context: Any) -> None:
    """The track list of ``sequence`` with add / remove, then only the picked track's elements."""
    tracks = sequence_tracks(nodes, sequence.index)
    if not tracks:
        layout.label(text="No tracks", icon="INFO")
        draw_operator(layout, "anno.sequence_track_add", text="Add Track", icon="ADD", index=sequence.index)
        return
    track = selected_track(root, tracks)
    row = layout.row()
    row.template_list(
        "ANNO_UL_tracks", "", root.anno.element, "sub_elements", root.anno.asset, "active_track_index", rows=4
    )
    side = row.column(align=True)
    draw_operator(side, "anno.sequence_track_add", text="", icon="ADD", index=sequence.index)
    if track is not None:
        draw_operator(side, "anno.sequence_track_remove", text="", icon="REMOVE", index=track.index)
        registry = panel_services(context).registry
        number = next(i for i, t in enumerate(tracks) if t is track)
        _draw_track(layout.box(), nodes, track, number, registry, catalogs(context).audio)


class ANNO_PT_sequences(bpy.types.Panel):
    bl_idname = "ANNO_PT_sequences"
    bl_label = "Sequences"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno Animation"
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
        """Draw playback, then the sequences of the asset."""
        layout = self.layout
        try:
            draw_catalogs(layout, context, "sequences", "audio", "conditions")
            root = find_asset_root(context.active_object)
            if root is not None:
                draw_playback(layout, root, context)
                draw_sequences(layout, root, context)
        except Exception:
            report_error("sequences panel failed to draw", once=True, logger=log)
            layout.label(text="Sequences panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_UL_sequences, ANNO_PT_sequences)
