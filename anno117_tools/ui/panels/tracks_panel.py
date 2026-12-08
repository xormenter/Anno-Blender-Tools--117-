"""ANNO_PT_tracks: the track list of the picked sequence and the picked track's elements; a sub-panel of Sequences."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge.error_log import report_error
from .panel_helpers import find_asset_root
from .sequences_panel import ANNO_PT_sequences, draw_picked_tracks

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 51  # after its parent ANNO_PT_sequences


class ANNO_PT_tracks(bpy.types.Panel):
    bl_idname = "ANNO_PT_tracks"
    bl_label = "Tracks"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno Animation"
    bl_parent_id = "ANNO_PT_sequences"
    bl_order = 0

    @classmethod
    def poll(cls, context: Any) -> bool:
        """The parent's rule: the active object belongs to an asset."""
        return bool(ANNO_PT_sequences.poll(context))

    def draw(self, context: Any) -> None:
        """Draw the tracks of the picked sequence."""
        layout = self.layout
        try:
            root = find_asset_root(context.active_object)
            if root is not None:
                draw_picked_tracks(layout, root, context)
        except Exception:
            report_error("tracks panel failed to draw", once=True, logger=log)
            layout.label(text="Tracks panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_tracks,)
