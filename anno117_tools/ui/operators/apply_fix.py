"""anno.apply_fix: run the fix-it of one validation issue."""

import logging

import bpy
from bpy.props import IntProperty

from ...bridge.services.project_service import ProjectService
from ...bridge.validation.bridge_rules import CODES, run_bridge_rules
from ...bridge.validation.fix_registry import find_fix
from ...core.errors import AnnoError
from ...core.validation.issue import Issue, Severity
from ..menus.menu_item import MenuItem
from .context_helpers import asset_of

log = logging.getLogger(__name__)


def issue_at(context: bpy.types.Context, index: int) -> Issue | None:
    """The stored issue ``index`` of the scene as an ``Issue``, None when out of range."""
    items = context.scene.anno_project.issues
    if not 0 <= index < len(items):
        return None
    item = items[index]
    return Issue(
        Severity[str(item.severity)],
        str(item.code),
        str(item.message),
        element_uid=str(item.element_uid) or None,
        fix_id=str(item.fix_id) or None,
    )


class ANNO_OT_apply_fix(bpy.types.Operator):
    bl_idname = "anno.apply_fix"
    bl_label = "Fix Issue"
    bl_description = "Apply the automatic fix of this validation issue"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    issue_index: IntProperty(name="Issue", default=-1)

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        if len(context.scene.anno_project.issues) == 0:
            cls.poll_message_set("There are no issues")
            return False
        return True

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            project = context.scene.anno_project
            index = self.issue_index if self.issue_index >= 0 else int(project.active_issue)
            issue = issue_at(context, index)
            if issue is None:
                self.report({"WARNING"}, "No such issue")
                return {"CANCELLED"}
            fix = find_fix(issue.fix_id) if issue.fix_id else None
            if fix is None:
                self.report({"INFO"}, "This issue has no automatic fix")
                return {"CANCELLED"}
            try:
                fix(context, issue)
            except AnnoError as exc:
                self.report({"ERROR"}, str(exc))
                return {"CANCELLED"}
            self._drop_resolved(context, issue)
            self.report({"INFO"}, f"Fixed: {issue.message}")
            return {"FINISHED"}
        except Exception:
            log.exception("apply_fix failed")
            self.report({"ERROR"}, "The fix failed (see log)")
            return {"CANCELLED"}

    @staticmethod
    def _drop_resolved(context: bpy.types.Context, issue: Issue) -> None:
        """Remove the fixed issue, and every bridge issue that the fix resolved on any object."""
        items = context.scene.anno_project.issues
        root = asset_of(context.active_object)
        still: set[tuple[str, str]] | None = None
        if root is not None:
            still = {(i.code, i.element_uid or "") for i in run_bridge_rules(root, ProjectService(context))}
        uid = issue.element_uid or ""
        for i in reversed(range(len(items))):
            item = items[i]
            same = item.fix_id == issue.fix_id and item.element_uid == uid
            resolved = still is not None and item.code in CODES and (str(item.code), str(item.element_uid)) not in still
            if same or resolved:
                items.remove(i)


MENU_ITEMS: tuple[MenuItem, ...] = ()
BPY_CLASSES = (ANNO_OT_apply_fix,)
REGISTER_PRIORITY = 30
