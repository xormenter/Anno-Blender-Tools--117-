"""UILists of the Feedback panel: the configs and the steps of the active loop, both over the flat ``sub_elements``."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge.error_log import report_error, short_message
from ...bridge.feedback import feedback_editor
from ...bridge.feedback.feedback_edit_state import (
    TIME_KEYS,
    active_config,
    active_loop,
    config_nodes,
)
from ...bridge.feedback.feedback_nodes import (
    BRANCH_ITEM,
    STEP,
    config_guids,
    config_summary,
    guid_label,
    node_int,
    node_text,
    sequence_label,
    step_rows,
    step_type_name,
    sub_nodes,
)
from ...bridge.feedback.sub_node import SubNode
from ...bridge.session_state import get_session
from ..panels.catalog_access import catalogs
from ..panels.panel_helpers import find_asset_root

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50

_SEQUENCE_KEYS = ("WalkSequence", "TurnSequence", "m_IdleSequenceID")
_ICONS = {
    0: "TRACKING_FORWARDS",
    1: "PAUSE",
    2: "TIME",
    3: "MOD_ARRAY",
    4: "CURVE_PATH",
    6: "HIDE_OFF",
    7: "LOCKED",
    9: "FULLSCREEN_ENTER",
    10: "LOOP_BACK",
    11: "FORCE_WIND",
    12: "SEQUENCE",
}


def seconds_text(ms: int | None) -> str:
    """``1.5`` for 1500 ms."""
    return "?" if ms is None else f"{ms / 1000:g}"


def step_summary(step: SubNode, sequences: Any) -> str:
    """``"Walk  a -> b  walk_normal x1.0"`` style line of one step; times in seconds."""
    kind = node_int(step, "elementType")
    parts = [step_type_name(kind)]
    if kind == 0:
        parts.append(f"{node_text(step, 'StartDummy') or '?'} -> {node_text(step, 'TargetDummy') or '?'}")
    elif kind in (10, 11):
        parts.append(node_text(step, "TurnToDummy" if kind == 10 else "CenterDummy") or "?")
    for key in _SEQUENCE_KEYS:
        value = node_int(step, key)
        if value is not None:
            parts.append(sequence_label(sequences, value))
            break
    keys = TIME_KEYS.get(-1 if kind is None else kind, ())
    if len(keys) == 2:
        parts.append(f"{seconds_text(node_int(step, keys[0]))}-{seconds_text(node_int(step, keys[1]))} s")
    elif keys:
        parts.append(f"+{seconds_text(node_int(step, keys[0]))} s")
    return "  ".join(parts)


def step_icon(step: SubNode) -> str:
    """Icon name of a step row."""
    kind = node_int(step, "elementType")
    return _ICONS.get(-1 if kind is None else kind, "DOT")


def row_depth(subs: Any, index: int) -> int:
    """How many steps / arms enclose sub ``index`` (the list indents by this)."""
    depth = 0
    parent = int(subs[index].parent)
    while parent >= 0 and depth < 64:
        if str(subs[parent].spec) in (STEP, BRANCH_ITEM):
            depth += 1
        parent = int(subs[parent].parent)
    return depth


def _config_rows(context: Any, data: Any, fresh: bool) -> tuple[list[SubNode], dict[int, int], Any]:
    """``(nodes, sub index -> config number, asset index)`` of ``data``, built once per redraw.

    ``filter_items`` runs before the rows of a redraw and rebuilds the entry (``fresh``); ``draw_item`` reuses it, so
    a list of n configs costs O(n) per redraw instead of O(n^2).
    """
    session = get_session()
    key = (data.as_pointer(), len(data.sub_elements))
    cached = session.config_rows
    if not fresh and isinstance(cached, tuple) and cached[0] == key:
        return cached[1]  # type: ignore[no-any-return]
    nodes = sub_nodes(data.sub_elements)
    numbers = {c.index: number for number, c in enumerate(config_nodes(nodes))}
    rows = (nodes, numbers, catalogs(context).assets)
    session.config_rows = (key, rows)
    return rows


class ANNO_UL_feedback_configs(bpy.types.UIList):
    bl_idname = "ANNO_UL_feedback_configs"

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
        """Draw ``<number>  <first actor> . N GUIDs . M steps``."""
        try:
            nodes, numbers, assets = _config_rows(context, data, fresh=False)
            node = nodes[index]
            number = numbers[index]
            pairs = config_guids(nodes, node)
            first = guid_label(assets, pairs[0][0]) if pairs else "no actor"
            row = layout.row(align=True)
            row.label(text=f"{number}  {first}  ·  {config_summary(nodes, node)}")
            root = find_asset_root(data.id_data)
            preview = getattr(root, "anno_feedback_preview", None)
            hidden = preview is not None and any(h.config_key == index and h.hidden for h in preview.hidden)
            if preview is not None and preview.show:
                eye = row.operator(
                    "anno.feedback_config_eye", text="", icon="HIDE_ON" if hidden else "HIDE_OFF", emboss=False
                )
                eye.config = index
        except Exception as exc:
            report_error("feedback config row failed to draw", once=True, logger=log)
            layout.label(text=f"Config {index}: {short_message(exc)}", icon="ERROR")

    def filter_items(self, context: Any, data: Any, propname: str) -> tuple[list[int], list[int]]:
        """Keep the configs only."""
        items = getattr(data, propname)
        flags = [0] * len(items)
        try:
            _nodes, numbers, _assets = _config_rows(context, data, fresh=True)
            for index in numbers:
                flags[index] = self.bitflag_filter_item
        except Exception:
            report_error("feedback config list filter failed", once=True, logger=log)
        return flags, []


class ANNO_UL_feedback_steps(bpy.types.UIList):
    bl_idname = "ANNO_UL_feedback_steps"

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
        """Draw one step (type icon, summary) or branch arm (``50 %``), indented by its depth."""
        try:
            subs = data.sub_elements
            node = SubNode(index, str(item.spec), str(item.list_key), int(item.parent), item)
            row = layout.row(align=True)
            for _ in range(row_depth(subs, index)):
                row.label(text="", icon="BLANK1")
            if node.spec == BRANCH_ITEM:
                row.label(text=f"{feedback_editor.arm_percent(data.id_data, index)} %", icon="DOT")
            else:
                row.label(text=step_summary(node, catalogs(context).sequences), icon=step_icon(node))
        except Exception as exc:
            report_error("feedback step row failed to draw", once=True, logger=log)
            layout.label(text=f"Step {index}: {short_message(exc)}", icon="ERROR")

    def filter_items(self, context: Any, data: Any, propname: str) -> tuple[list[int], list[int]]:
        """Keep the rows of the active config's active loop."""
        items = getattr(data, propname)
        flags = [0] * len(items)
        try:
            nodes = sub_nodes(items)
            group = data.id_data
            config = active_config(group, nodes)
            view = None if config is None else active_loop(group, nodes, config)
            if view is not None and view.container is not None:
                for node, _depth in step_rows(nodes, view.container):
                    flags[node.index] = self.bitflag_filter_item
        except Exception:
            report_error("feedback step list filter failed", once=True, logger=log)
        return flags, []


BPY_CLASSES = (ANNO_UL_feedback_configs, ANNO_UL_feedback_steps)
