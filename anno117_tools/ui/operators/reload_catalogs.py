"""anno.reload_catalogs: drop the cached game catalogs so the panels load them again (retries failed loads)."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge.catalog_status import CatalogPhase
from ...bridge.error_log import report_error
from ..panels.catalog_access import LABELS, catalog_status, reset_catalogs

log = logging.getLogger(__name__)


class ANNO_OT_reload_catalogs(bpy.types.Operator):
    bl_idname = "anno.reload_catalogs"
    bl_label = "Reload Catalogs"
    bl_description = "Load the asset, sequence and condition catalogs of the game folder again"
    bl_options = {"INTERNAL"}  # noqa: RUF012

    @classmethod
    def description(cls, _context: Any, _properties: Any) -> str:
        failed = [
            f"{label} ({catalog_status(name).error})"
            for name, label in LABELS.items()
            if catalog_status(name).phase is CatalogPhase.FAILED
        ]
        if not failed:
            return cls.bl_description
        return f"Failed to load: {'; '.join(failed)}. Load the catalogs again"

    def execute(self, context: Any) -> set[str]:
        try:
            reset_catalogs()
            for area in context.screen.areas if context.screen else ():
                area.tag_redraw()
        except Exception:
            report_error("catalog reload failed", logger=log)
            self.report({"ERROR"}, "Could not reload the catalogs (see log)")
            return {"CANCELLED"}
        self.report({"INFO"}, "Catalogs will be reloaded")
        return {"FINISHED"}


BPY_CLASSES = (ANNO_OT_reload_catalogs,)
