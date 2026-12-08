"""ANNO_PT_animations: the ANIMATION clips of a skinned model of the asset as a list, each with Play (14 §3.3)."""

from __future__ import annotations

import logging
from typing import Any, ClassVar

import bpy

from ...bridge.animation.preview_driver import has_preview
from ...bridge.animation.sequence_rows import model_clips
from ...bridge.error_log import report_error
from .panel_helpers import draw_operator, find_asset_root

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50
LIST_ROWS = 6


def skinned_models(root: Any) -> list[Any]:
    """The armatures of the asset that have ANIMATION configs, in hierarchy order."""
    if root is None:
        return []
    return [o for o in root.children_recursive if o.type == "ARMATURE" and model_clips(o)]


def animation_model(context: Any) -> Any:
    """The model whose clips are listed: the active armature, else the one picked in the panel, else the first.

    An active armature without clips but with an Action still counts, for "Add as Anno animation".
    """
    obj = getattr(context, "active_object", None)
    root = find_asset_root(obj)
    if root is None:
        return None
    models = skinned_models(root)
    if obj is not None and obj.type == "ARMATURE" and obj is not root:
        data = obj.animation_data
        if obj in models or (data is not None and data.action is not None):
            return obj
    picked = root.anno.asset.animation_model
    if picked is not None and picked in models:
        return picked
    return models[0] if models else None


class ANNO_PT_animations(bpy.types.Panel):
    bl_idname = "ANNO_PT_animations"
    bl_label = "Animations"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno Animation"
    bl_order = 20
    bl_options: ClassVar[set[str]] = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Visible while the active object belongs to an asset that has clips (or is an armature with an Action)."""
        try:
            return animation_model(context) is not None
        except Exception:
            log.exception("animations panel poll failed")
            return False

    def draw(self, context: Any) -> None:
        """Model picker (several skinned models), the clip list, then Load all / Bind pose."""
        layout = self.layout
        try:
            model = animation_model(context)
            if model is None:
                return
            root = find_asset_root(model)
            if root is not None and len(skinned_models(root)) > 1:
                layout.prop(root.anno.asset, "animation_model", text="Model", icon="ARMATURE_DATA")
            if model_clips(model):
                layout.template_list(
                    "ANNO_UL_clips",
                    "",
                    model.anno.element,
                    "sub_elements",
                    model.anno.model,
                    "active_clip",
                    rows=LIST_ROWS,
                    maxrows=LIST_ROWS,
                )
            if model.animation_data is not None and model.animation_data.action is not None:
                draw_operator(layout, "anno.add_anno_animation", text="Add as Anno animation", icon="ACTION")
            row = layout.row(align=True)
            draw_operator(
                row, "anno.load_animations", text="Load all", icon="IMPORT", object_name=model.name, whole_asset=True
            )
            if has_preview(model):
                draw_operator(row, "anno.stop_clip", text="Bind pose", icon="ARMATURE_DATA", object_name=model.name)
        except Exception:
            report_error("animations panel failed to draw", once=True, logger=log)
            layout.label(text="Animations panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_animations,)
