"""anno.reload_catalogs: drop the cached game catalogs so the panels load them again (retries failed loads)."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ..panels.catalog_access import reset_catalogs

log = logging.getLogger(__name__)


class ANNO_OT_reload_catalogs(bpy.types.Operator):
    bl_idname = "anno.reload_catalogs"
    bl_label = "Reload Catalogs"
    bl_description = "Load the asset, sequence and condition catalogs of the game folder again"
    bl_options = {"INTERNAL"}  # noqa: RUF012

    def execute(self, context: Any) -> set[str]:
        try:
            reset_catalogs()
            for area in context.screen.areas if context.screen else ():
                area.tag_redraw()
        except Exception:
            log.exception("catalog reload failed")
            self.report({"ERROR"}, "Could not reload the catalogs (see log)")
            return {"CANCELLED"}
        self.report({"INFO"}, "Catalogs will be reloaded")
        return {"FINISHED"}


BPY_CLASSES = (ANNO_OT_reload_catalogs,)
