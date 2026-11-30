"""Object.anno_feedback_edit: the selection of the Feedback panel and the proxies for values shown converted (16 §8.3).

The indices are UI state of the FEEDBACK_GROUP object: ``config_index`` and ``step_index`` are indices into its
``sub_elements`` (they are the active indices of the two lists), ``loop_index`` is the loop number (0..2).
``time_a`` / ``time_b`` show the time fields of the active step in seconds (stored in ms); ``arm_percent`` is the
per-arm share of the active branch arm (stored cumulatively).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import bpy
from bpy.props import FloatProperty, IntProperty

from ..feedback import feedback_editor, feedback_field_edit
from ..feedback.feedback_edit_state import TIME_KEYS, active_step
from ..feedback.feedback_nodes import BRANCH_ITEM, sub_nodes
from ..mapping.condition_state import asset_root

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 6


def _resim(group: Any) -> None:
    try:
        from ..feedback.actor_driver import schedule_resim

        schedule_resim(asset_root(group))
    except Exception:
        log.exception("feedback re-sim could not be scheduled")


def _step(props: Any) -> tuple[Any, Any]:
    group = props.id_data
    return group, active_step(group, sub_nodes(group.anno.element.sub_elements))


def _time_get(slot: int) -> Callable[[Any], float]:
    def get(self: Any) -> float:
        try:
            _group, step = _step(self)
            keys = TIME_KEYS.get(feedback_field_edit_kind(step), ())
            if step is None or slot >= len(keys):
                return 0.0
            item = step.data.fields.get(keys[slot])
            return 0.0 if item is None else int(item.int_value) / 1000.0
        except Exception:
            log.exception("feedback time read failed")
            return 0.0

    return get


def _time_set(slot: int) -> Callable[[Any, float], None]:
    def set_(self: Any, value: float) -> None:
        try:
            group, step = _step(self)
            keys = TIME_KEYS.get(feedback_field_edit_kind(step), ())
            if step is not None and slot < len(keys):
                feedback_field_edit.set_value(group, step.index, keys[slot], round(value * 1000))
                _resim(group)
        except Exception:
            log.exception("feedback time write failed")

    return set_


def feedback_field_edit_kind(step: Any) -> int:
    """``elementType`` of ``step`` (-1 when there is no step)."""
    if step is None:
        return -1
    item = step.data.fields.get("elementType")
    return -1 if item is None else int(item.int_value)


def _percent_get(self: Any) -> int:
    try:
        group, step = _step(self)
        if step is None or step.spec != BRANCH_ITEM:
            return 0
        return feedback_editor.arm_percent(group, step.index)
    except Exception:
        log.exception("feedback arm percent read failed")
        return 0


def _percent_set(self: Any, value: int) -> None:
    try:
        group, step = _step(self)
        if step is not None and step.spec == BRANCH_ITEM:
            feedback_editor.set_arm_percent(group, step.index, value)
            _resim(group)
    except Exception:
        log.exception("feedback arm percent write failed")


class AnnoFeedbackEditProperties(bpy.types.PropertyGroup):
    config_index: IntProperty(name="Config", default=-1, description="Sub-element index of the picked config")  # type: ignore[valid-type]
    loop_index: IntProperty(name="Loop", default=0, min=0, max=2, description="Number of the picked loop")  # type: ignore[valid-type]
    step_index: IntProperty(name="Step", default=-1, description="Sub-element index of the picked step or arm")  # type: ignore[valid-type]
    time_a: FloatProperty(  # type: ignore[valid-type]
        name="Min", subtype="TIME_ABSOLUTE", min=0.0, get=_time_get(0), set=_time_set(0)
    )
    time_b: FloatProperty(  # type: ignore[valid-type]
        name="Max", subtype="TIME_ABSOLUTE", min=0.0, get=_time_get(1), set=_time_set(1)
    )
    arm_percent: IntProperty(name="Share", min=0, max=100, subtype="PERCENTAGE", get=_percent_get, set=_percent_set)  # type: ignore[valid-type]


BPY_CLASSES = (AnnoFeedbackEditProperties,)


def register_extra() -> None:
    bpy.types.Object.anno_feedback_edit = bpy.props.PointerProperty(type=AnnoFeedbackEditProperties)  # type: ignore[attr-defined]


def unregister_extra() -> None:
    if hasattr(bpy.types.Object, "anno_feedback_edit"):
        del bpy.types.Object.anno_feedback_edit
