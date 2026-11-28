"""anno.select_issue: select the object an issue refers to."""

import logging

import bpy
from bpy.props import IntProperty

from ..menus.menu_item import MenuItem

log = logging.getLogger(__name__)


class ANNO_OT_select_issue(bpy.types.Operator):
    bl_idname = "anno.select_issue"
    bl_label = "Select Issue Object"
    bl_description = "Select the object this validation issue refers to"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    index: IntProperty(name="Issue", default=-1)

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        if len(context.scene.anno_project.issues) == 0:
            cls.poll_message_set("There are no issues")
            return False
        return True

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            project = context.scene.anno_project
            index = self.index if self.index >= 0 else int(project.active_issue)
            if not 0 <= index < len(project.issues):
                self.report({"WARNING"}, "No such issue")
                return {"CANCELLED"}
            uid = str(project.issues[index].element_uid)
            if not uid:
                self.report({"INFO"}, "This issue has no object")
                return {"CANCELLED"}
            target = next((o for o in context.scene.objects if str(o.anno.element.uid) == uid), None)
            if target is None:
                self.report({"WARNING"}, "The object of this issue was not found")
                return {"CANCELLED"}
            for other in context.selected_objects:
                other.select_set(False)
            target.select_set(True)
            context.view_layer.objects.active = target
            return {"FINISHED"}
        except Exception:
            log.exception("select_issue failed")
            self.report({"ERROR"}, "Could not select the issue object (see log)")
            return {"CANCELLED"}


MENU_ITEMS: tuple[MenuItem, ...] = ()
BPY_CLASSES = (ANNO_OT_select_issue,)
REGISTER_PRIORITY = 30
