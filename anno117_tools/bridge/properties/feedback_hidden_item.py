"""AnnoFeedbackHiddenItem: the eye of one feedback config in the preview (see feedback_preview_properties)."""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, IntProperty

REGISTER_PRIORITY = 0


class AnnoFeedbackHiddenItem(bpy.types.PropertyGroup):
    config_key: IntProperty(name="Config", default=0)  # type: ignore[valid-type]
    hidden: BoolProperty(name="Hidden", default=False, update=lambda self, _c: _changed(self))  # type: ignore[valid-type]


def _changed(item: bpy.types.PropertyGroup) -> None:
    from ..feedback.actor_driver import schedule_visibility

    schedule_visibility(item.id_data)


BPY_CLASSES = (AnnoFeedbackHiddenItem,)
