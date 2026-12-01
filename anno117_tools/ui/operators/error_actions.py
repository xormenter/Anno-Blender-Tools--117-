"""The actions of the Project panel's error counter: show the recent errors, open the log file, clear the list."""

from __future__ import annotations

import logging
import time
from typing import Any

import bpy

from ...bridge.error_log import clear_errors, report_error
from ...bridge.services.settings_provider import get_settings
from ...bridge.session_state import get_session
from ...core.infra.logging_setup import get_log_path

log = logging.getLogger(__name__)

POPUP_WIDTH = 700


class ANNO117_OT_show_errors(bpy.types.Operator):
    bl_idname = "anno117.show_errors"
    bl_label = "Show Errors"
    bl_description = "List the recent errors of this session, newest first"
    bl_options = {"INTERNAL"}  # noqa: RUF012

    def invoke(self, context: Any, _event: Any) -> set[str]:
        return set(context.window_manager.invoke_popup(self, width=POPUP_WIDTH))

    def draw(self, _context: Any) -> None:
        errors = get_session().errors
        if not errors:
            self.layout.label(text="No errors", icon="CHECKMARK")
        for entry in reversed(errors):
            column = self.layout.box().column(align=True)
            column.label(text=f"{time.strftime('%H:%M:%S', time.localtime(entry.time))}  {entry.context}", icon="ERROR")
            if entry.message:
                column.label(text=entry.message)

    def execute(self, _context: Any) -> set[str]:
        """Scripts: print nothing, just succeed."""
        return {"FINISHED"}


class ANNO117_OT_open_log(bpy.types.Operator):
    bl_idname = "anno117.open_log"
    bl_label = "Open Log"
    bl_description = "Open the add-on's log file"
    bl_options = {"INTERNAL"}  # noqa: RUF012

    def execute(self, context: Any) -> set[str]:
        try:
            path = get_log_path(get_settings(context).cache_dir)
            if not path.is_file():
                self.report({"ERROR"}, f"No log file at {path}")
                return {"CANCELLED"}
            bpy.ops.wm.path_open(filepath=str(path))
        except Exception:
            report_error("the log file could not be opened", logger=log)
            self.report({"ERROR"}, "Could not open the log file")
            return {"CANCELLED"}
        return {"FINISHED"}


class ANNO117_OT_clear_errors(bpy.types.Operator):
    bl_idname = "anno117.clear_errors"
    bl_label = "Clear Errors"
    bl_description = "Empty the list of recent errors (the log file keeps them)"
    bl_options = {"INTERNAL"}  # noqa: RUF012

    def execute(self, _context: Any) -> set[str]:
        clear_errors()
        return {"FINISHED"}


BPY_CLASSES = (ANNO117_OT_show_errors, ANNO117_OT_open_log, ANNO117_OT_clear_errors)
