"""ANNO_PT_validation: the issue list of the last validation or export; a sub-panel of Asset."""

from __future__ import annotations

import logging
from typing import Any, ClassVar

import bpy

from ...bridge.error_log import report_error
from .panel_helpers import active_element_object, draw_operator, find_asset_root

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 51  # after its parent ANNO_PT_asset


def issue_counts(issues: Any) -> tuple[int, int, int]:
    """(errors, warnings, infos) of a collection of issue items."""
    names = [str(i.severity) for i in issues]
    return names.count("ERROR"), names.count("WARNING"), names.count("INFO")


def summary_text(issues: Any) -> str:
    """One line such as ``2 errors, 1 warning`` (``No issues`` when empty)."""
    errors, warnings, infos = issue_counts(issues)
    if errors + warnings + infos == 0:
        return "No issues"
    parts = [
        f"{n} {word}{'' if n == 1 else 's'}"
        for n, word in ((errors, "error"), (warnings, "warning"), (infos, "info"))
        if n
    ]
    return ", ".join(parts)


class ANNO_PT_validation(bpy.types.Panel):
    bl_idname = "ANNO_PT_validation"
    bl_label = "Validation"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno"
    bl_parent_id = "ANNO_PT_asset"
    bl_order = 20
    bl_options: ClassVar[set[str]] = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Shown when the active object belongs to an asset (the parent Asset panel's rule)."""
        return find_asset_root(active_element_object(context)) is not None

    def draw_header_preset(self, context: Any) -> None:
        """The issue count, right-aligned in the header."""
        try:
            project = getattr(context.scene, "anno_project", None)
            if project is not None:
                errors, warnings, _infos = issue_counts(project.issues)
                icon = "ERROR" if errors else ("INFO" if warnings else "CHECKMARK")
                self.layout.label(text=str(errors + warnings) if errors + warnings else "", icon=icon)
        except Exception:
            report_error("validation panel header failed to draw", once=True, logger=log)

    def draw(self, context: Any) -> None:
        """Validate button, summary and the issue list."""
        layout = self.layout
        try:
            project = context.scene.anno_project
            draw_operator(layout, "anno.validate_asset", text="Validate", icon="CHECKMARK")
            layout.label(text=summary_text(project.issues))
            if len(project.issues) > 0:
                layout.template_list("ANNO_UL_issues", "", project, "issues", project, "active_issue", rows=5)
        except Exception:
            report_error("validation panel failed to draw", once=True, logger=log)
            layout.label(text="Validation panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_validation,)
