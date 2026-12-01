"""Operators of the sequence and clip preview (14 §3.1, §3.3): show a sequence, all assets, play / load clips."""

from __future__ import annotations

import logging
from typing import Any

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from ...bridge import kinds
from ...bridge.animation.animation_loader import MISSING, load_clip, scene_fps
from ...bridge.animation.preview_driver import play_clip, start_sequence, stop_clip, stop_sequence
from ...bridge.animation.sequence_rows import asset_sequences, model_clips
from ...bridge.error_log import report_error
from ...bridge.mapping.condition_state import asset_root
from ...bridge.services.project_service import ProjectService
from ...bridge.session_state import get_session

log = logging.getLogger(__name__)


def _root(context: bpy.types.Context) -> Any:
    obj = getattr(context, "active_object", None)
    return asset_root(obj) if obj is not None else None


def _model(context: bpy.types.Context, name: str) -> Any:
    obj = bpy.data.objects.get(name) if name else getattr(context, "active_object", None)
    return obj if obj is not None and obj.type == "ARMATURE" else None


def _report_problems(op: bpy.types.Operator, problems: list[str]) -> None:
    if problems:
        more = f" (+{len(problems) - 1} more, see log)" if len(problems) > 1 else ""
        op.report({"WARNING"}, f"{problems[0]}{more}")


class ANNO_OT_show_sequence(bpy.types.Operator):
    bl_idname = "anno.show_sequence"
    bl_label = "Show Sequence"
    bl_description = (
        "Preview this sequence: its clips play on their models and its condition bits switch on. "
        "Press Space in the viewport to play"
    )
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    uid: StringProperty(name="Sequence", default="")  # empty: no sequence

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _root(context) is not None

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            root = _root(context)
            if not self.uid:
                stop_sequence(root)
                return {"FINISHED"}
            _report_problems(self, start_sequence(root, self.uid, ProjectService(context).file_system()))
            return {"FINISHED"}
        except Exception:
            log.exception("show_sequence failed")
            self.report({"ERROR"}, "Could not show the sequence (see log)")
            return {"CANCELLED"}


def _sequence_items(_self: Any, context: Any) -> list[tuple[str, str, str]]:
    """Search items of the active asset's sequences; kept in the session state (Blender needs the strings)."""
    items = [("", "None (static)", "No sequence")]
    try:
        from ..panels.asset_panel import sequence_choice_label
        from ..panels.catalog_access import catalogs

        root = _root(context)
        if root is not None:
            catalog = catalogs(context).sequences
            items += [(s.uid, sequence_choice_label(catalog, s), "") for s in asset_sequences(root)]
    except Exception:
        report_error("sequence items failed", once=True, logger=log)
    get_session().sequence_items = items
    return items


class ANNO_OT_choose_sequence(bpy.types.Operator):
    bl_idname = "anno.choose_sequence"
    bl_label = "Choose Sequence"
    bl_description = "Search the asset's sequences and preview one"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012
    bl_property = "sequence"

    sequence: EnumProperty(name="Sequence", items=_sequence_items)

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _root(context) is not None

    def invoke(self, context: bpy.types.Context, _event: Any) -> set[str]:
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        return bpy.ops.anno.show_sequence(uid=str(self.sequence))  # type: ignore[no-any-return]


class ANNO_OT_sequence_on_all_assets(bpy.types.Operator):
    bl_idname = "anno.sequence_on_all_assets"
    bl_label = "Use on All Assets"
    bl_description = "Show the sequence with the same SequenceID on every asset in the scene that has one"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    sequence_id: IntProperty(name="SequenceID", default=-1)

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            fs = ProjectService(context).file_system()
            shown = 0
            problems: list[str] = []
            for root in [o for o in context.scene.objects if str(o.anno.kind) == kinds.ASSET]:
                match = next((s for s in asset_sequences(root) if s.sequence_id == self.sequence_id), None)
                if match is not None:
                    problems += start_sequence(root, match.uid, fs)
                    shown += 1
            _report_problems(self, problems)
            self.report({"INFO"}, f"Sequence shown on {shown} asset(s)")
            return {"FINISHED"}
        except Exception:
            log.exception("sequence_on_all_assets failed")
            self.report({"ERROR"}, "Could not show the sequence (see log)")
            return {"CANCELLED"}


class ANNO_OT_play_clip(bpy.types.Operator):
    bl_idname = "anno.play_clip"
    bl_label = "Play Clip"
    bl_description = "Play this animation on the model alone (no sequence) and start playback"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    object_name: StringProperty(name="Model", default="")
    position: IntProperty(name="Animation", default=0, min=0)
    start: BoolProperty(name="Start Playback", default=True, options={"SKIP_SAVE"})

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            model = _model(context, self.object_name)
            if model is None:
                self.report({"WARNING"}, "No skinned model")
                return {"CANCELLED"}
            action = play_clip(model, self.position, ProjectService(context).file_system())
            if int(action.get(MISSING, 0)):
                self.report({"WARNING"}, f"{int(action[MISSING])} joints of the clip are not in {model.name}")
            screen = context.screen
            if self.start and screen is not None and not screen.is_animation_playing:
                bpy.ops.screen.animation_play()
            return {"FINISHED"}
        except Exception as exc:
            log.exception("play_clip failed")
            self.report({"ERROR"}, f"Could not play the clip: {exc}")
            return {"CANCELLED"}


class ANNO_OT_stop_clip(bpy.types.Operator):
    bl_idname = "anno.stop_clip"
    bl_label = "Stop Clip"
    bl_description = "Back to the bind pose of this model"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    object_name: StringProperty(name="Model", default="")

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            model = _model(context, self.object_name)
            if model is not None:
                stop_clip(model)
            return {"FINISHED"}
        except Exception:
            log.exception("stop_clip failed")
            return {"CANCELLED"}


class ANNO_OT_load_animations(bpy.types.Operator):
    bl_idname = "anno.load_animations"
    bl_label = "Load Animations"
    bl_description = "Read the animation files of this model (or of every skinned model of the asset) as Actions"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    object_name: StringProperty(name="Model", default="")
    whole_asset: BoolProperty(name="Whole Asset", default=False)

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            model = _model(context, self.object_name)
            root = asset_root(model if model is not None else context.active_object)
            if self.whole_asset and root is not None:
                models = [o for o in root.children_recursive if o.type == "ARMATURE" and model_clips(o)]
            else:
                models = [model] if model is not None else []
            fs = ProjectService(context).file_system()
            fps = scene_fps(context.scene)
            loaded, problems = 0, []
            for obj in models:
                for position in range(len(model_clips(obj))):
                    try:
                        load_clip(obj, position, fs, fps)
                        loaded += 1
                    except Exception as exc:
                        log.warning("clip %d of %s: %s", position, obj.name, exc)
                        problems.append(f"{obj.name}: {exc}")
            _report_problems(self, problems)
            self.report({"INFO"}, f"{loaded} animation(s) loaded")
            return {"FINISHED"}
        except Exception:
            log.exception("load_animations failed")
            self.report({"ERROR"}, "Could not load the animations (see log)")
            return {"CANCELLED"}


BPY_CLASSES = (
    ANNO_OT_show_sequence,
    ANNO_OT_choose_sequence,
    ANNO_OT_sequence_on_all_assets,
    ANNO_OT_play_clip,
    ANNO_OT_stop_clip,
    ANNO_OT_load_animations,
)
