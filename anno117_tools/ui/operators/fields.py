"""anno.add_field, anno.remove_field, anno.remove_raw_tag: edit the field set of the active element (M12)."""

import logging
from typing import Any

import bpy
from bpy.props import EnumProperty, IntProperty, StringProperty

from ...bridge.animation.animation_loader import read_clip
from ...bridge.animation.sequence_rows import clip_name, model_clips
from ...bridge.mapping.condition_state import asset_root
from ...bridge.mapping.light_color import refresh_light
from ...bridge.mapping.new_elements import default_value, has_default
from ...bridge.properties.field_access import find_field, get_scalar, set_scalar, set_vector
from ...bridge.services.project_service import ProjectService
from ...core.schema.field_spec import FieldKind, FieldSpec
from ...core.sequences.track_element import field_int
from ..menus.menu_item import MenuItem
from .context_helpers import schema_registry

log = logging.getLogger(__name__)

_ORDER_SEP = "|"
_SCALAR_KINDS = (FieldKind.INT, FieldKind.BOOL, FieldKind.FLOAT, FieldKind.STRING, FieldKind.PATH)
_item_cache: list[tuple[str, str, str]] = []
_enum_cache: list[tuple[str, str, str]] = []
_sound_cache: list[tuple[str, str, str]] = []
_animation_cache: list[tuple[str, str, str]] = []
_sound_source: list[object] = [None]  # the catalog _sound_cache was built from


def _element_data(context: bpy.types.Context) -> bpy.types.bpy_struct | None:
    obj = context.active_object
    if obj is None or not obj.anno.element.spec:
        return None
    return obj.anno.element  # type: ignore[no-any-return]


def _asset_element(context: bpy.types.Context) -> Any:
    """Element data of the active object's asset root (the owner of the sequences)."""
    obj = context.active_object
    root = asset_root(obj) if obj is not None else None
    return None if root is None else root.anno.element


def _spec_fields(data: bpy.types.bpy_struct) -> tuple[FieldSpec, ...]:
    registry = schema_registry()
    spec = str(data.spec)  # type: ignore[attr-defined]
    return registry.spec(spec).fields if registry.has_spec(spec) else ()


def absent_fields(data: bpy.types.bpy_struct) -> list[FieldSpec]:
    """Optional fields of the element's spec that it does not have yet and that have a default."""
    present = {item.name for item in data.fields}  # type: ignore[attr-defined]
    return [f for f in _spec_fields(data) if f.optional and f.key not in present and has_default(f)]


def _items(self: bpy.types.Operator, context: bpy.types.Context) -> list[tuple[str, str, str]]:
    data = _element_data(context)
    _item_cache[:] = [] if data is None else [(f.key, f.key, f.help) for f in absent_fields(data)]
    if not _item_cache:
        _item_cache.append(("", "(none)", "No optional field is missing"))
    return _item_cache


class ANNO_OT_add_field(bpy.types.Operator):
    bl_idname = "anno.add_field"
    bl_label = "Add Field"
    bl_description = "Add an optional field of the active element with its default value"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    field: EnumProperty(name="Field", items=_items)

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        data = _element_data(context)
        if data is None or not absent_fields(data):
            cls.poll_message_set("Select an Anno element with missing optional fields")
            return False
        return True

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        if self.properties.is_property_set("field"):  # drawn per field by the panels: no dialog needed
            return self.execute(context)
        return set(context.window_manager.invoke_props_dialog(self))

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            data = _element_data(context)
            spec = next((f for f in absent_fields(data) if f.key == self.field), None) if data is not None else None
            if data is None or spec is None:
                self.report({"WARNING"}, "Choose a field")
                return {"CANCELLED"}
            value = default_value(spec)
            if spec.kind in _SCALAR_KINDS:
                set_scalar(data.fields, spec.key, spec.kind, value)
            elif spec.kind is FieldKind.VECTOR and isinstance(value, tuple):
                set_vector(data.fields, spec.key, [float(v) if v is not None else None for v in value])  # type: ignore[arg-type]
            else:
                self.report({"WARNING"}, f"{spec.key} cannot be added here")
                return {"CANCELLED"}
            refresh_light(context.active_object, context.scene)
            return {"FINISHED"}
        except Exception:
            log.exception("add_field failed")
            self.report({"ERROR"}, "Could not add the field (see log)")
            return {"CANCELLED"}


class ANNO_OT_remove_field(bpy.types.Operator):
    bl_idname = "anno.remove_field"
    bl_label = "Remove Field"
    bl_description = "Remove an optional field from the active element"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    key: StringProperty(name="Field")

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        if _element_data(context) is None:
            cls.poll_message_set("Select an Anno element")
            return False
        return True

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            data = _element_data(context)
            assert data is not None
            spec = next((f for f in _spec_fields(data) if f.key == self.key), None)
            if spec is not None and not spec.optional:
                self.report({"WARNING"}, f"{self.key} is required")
                return {"CANCELLED"}
            index = next((i for i, item in enumerate(data.fields) if item.name == self.key), -1)  # type: ignore[attr-defined]
            if index < 0:
                self.report({"WARNING"}, f"No field {self.key}")
                return {"CANCELLED"}
            data.fields.remove(index)  # type: ignore[attr-defined]
            keys = [k for k in str(data.order).split(_ORDER_SEP) if k and k != self.key]  # type: ignore[attr-defined]
            data.order = _ORDER_SEP.join(keys)  # type: ignore[attr-defined]
            refresh_light(context.active_object, context.scene)
            return {"FINISHED"}
        except Exception:
            log.exception("remove_field failed")
            self.report({"ERROR"}, "Could not remove the field (see log)")
            return {"CANCELLED"}


class ANNO_OT_remove_raw_tag(bpy.types.Operator):
    bl_idname = "anno.remove_raw_tag"
    bl_label = "Remove Raw Tag"
    bl_description = "Remove an unmapped tag from the active element"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    index: IntProperty(name="Index", default=0, min=0)

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        data = _element_data(context)
        if data is None or len(data.raw) == 0:  # type: ignore[attr-defined]
            cls.poll_message_set("The active element has no raw tags")
            return False
        return True

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            data = _element_data(context)
            assert data is not None
            if self.index >= len(data.raw):  # type: ignore[attr-defined]
                self.report({"WARNING"}, "No such raw tag")
                return {"CANCELLED"}
            data.raw.remove(self.index)  # type: ignore[attr-defined]
            order: list[str] = []
            for key in str(data.order).split(_ORDER_SEP):  # type: ignore[attr-defined]
                if key.startswith("~") and key[1:].isdigit():
                    n = int(key[1:])
                    if n == self.index:
                        continue
                    key = f"~{n - 1 if n > self.index else n}"
                if key:
                    order.append(key)
            data.order = _ORDER_SEP.join(order)  # type: ignore[attr-defined]
            return {"FINISHED"}
        except Exception:
            log.exception("remove_raw_tag failed")
            self.report({"ERROR"}, "Could not remove the raw tag (see log)")
            return {"CANCELLED"}


def _target(context: bpy.types.Context, sub_index: int, key: str) -> tuple[FieldSpec | None, Any] | None:
    """(field spec, field item) of ``key`` on the active element or its flattened sub-element."""
    data = _element_data(context)
    if data is None:
        return None
    if sub_index >= 0:
        if sub_index >= len(data.sub_elements):  # type: ignore[attr-defined]
            return None
        data = data.sub_elements[sub_index]  # type: ignore[attr-defined]
    registry = schema_registry()
    spec = None
    if registry.has_spec(str(data.spec)):  # type: ignore[attr-defined]
        spec = next((f for f in registry.spec(str(data.spec)).fields if f.key == key), None)  # type: ignore[attr-defined]
    item = find_field(data.fields, key)  # type: ignore[attr-defined]
    return None if item is None else (spec, item)


def _enum_items(self: bpy.types.Operator, context: bpy.types.Context) -> list[tuple[str, str, str]]:
    found = _target(context, self.sub_index, self.key)  # type: ignore[attr-defined]
    spec = found[0] if found else None
    rows = (
        [(str(v), str(label), str(desc)) for v, label, desc in schema_registry().enum(spec.enum)]
        if spec and spec.enum
        else []
    )
    _enum_cache[:] = rows or [("0", "(none)", "")]
    return _enum_cache


class ANNO_OT_set_enum_field(bpy.types.Operator):
    bl_idname = "anno.set_enum_field"
    bl_label = "Set Enum Field"
    bl_description = "Choose the value of an enum field of the active element"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    key: StringProperty(name="Field")
    sub_index: IntProperty(name="Sub Element", default=-1)
    value: EnumProperty(name="Value", items=_enum_items)

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _element_data(context) is not None

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        found = _target(context, self.sub_index, self.key)
        if found is not None:
            current = str(found[1].int_value)
            if any(row[0] == current for row in _enum_items(self, context)):
                self.value = current
        return set(context.window_manager.invoke_props_dialog(self))

    def draw(self, context: bpy.types.Context) -> None:
        # key and sub_index are internal routing: show the field name and the choice only
        self.layout.use_property_split = True
        self.layout.prop(self, "value", text=self.key)

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            found = _target(context, self.sub_index, self.key)
            if found is None or not self.value.lstrip("-").isdigit():
                self.report({"WARNING"}, f"Cannot set {self.key}")
                return {"CANCELLED"}
            found[1].int_value = int(self.value)
            return {"FINISHED"}
        except Exception:
            log.exception("set_enum_field failed")
            self.report({"ERROR"}, "Could not set the value (see log)")
            return {"CANCELLED"}


def _sound_items(_self: bpy.types.Operator, context: bpy.types.Context) -> list[tuple[str, str, str]]:
    """Every sound of the game by name. Blender calls this repeatedly, so the list is built once per catalog."""
    try:
        from ..panels.catalog_access import catalogs

        index = catalogs(context).audio
        if index is not None:
            if not _sound_cache or _sound_source[0] is not index:
                found = index.search("", limit=len(index), template_filter="Audio")
                _sound_cache[:] = [(str(g), f"{name}  ({g})", "") for g, name, _t in sorted(found, key=lambda r: r[1])]
                _sound_source[0] = index
            if _sound_cache:
                return _sound_cache
    except Exception:
        log.exception("sound items failed")
    _sound_source[0] = None
    _sound_cache[:] = [("0", "(sound catalog not loaded)", "")]
    return _sound_cache


class ANNO_OT_pick_sound(bpy.types.Operator):
    bl_idname = "anno.pick_sound"
    bl_label = "Pick Sound"
    bl_description = "Search the game's sounds by name and set the GUID of this sound element"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012
    bl_property = "sound"

    sub_index: IntProperty(name="Sub Element", default=-1)
    sound: EnumProperty(name="Sound", items=_sound_items)

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _asset_element(context) is not None

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            data = _asset_element(context)
            if data is None or not 0 <= self.sub_index < len(data.sub_elements) or int(self.sound) <= 0:
                self.report({"WARNING"}, "Cannot set the sound")
                return {"CANCELLED"}
            set_scalar(data.sub_elements[self.sub_index].fields, "GUID", FieldKind.INT, int(self.sound))
            return {"FINISHED"}
        except Exception:
            log.exception("pick_sound failed")
            self.report({"ERROR"}, "Could not set the sound (see log)")
            return {"CANCELLED"}


def _element_clips(context: bpy.types.Context, sub_index: int) -> list[tuple[str, float, int]]:
    """Clips of the model that the track element ``sub_index`` targets with its ``ModelID``."""
    data = _asset_element(context)
    if data is None or not 0 <= sub_index < len(data.sub_elements):
        return []
    item = find_field(data.sub_elements[sub_index].fields, "ModelID")
    model = None if item is None else item.ref_object
    return [] if model is None else model_clips(model)


def _animation_items(self: bpy.types.Operator, context: bpy.types.Context) -> list[tuple[str, str, str]]:
    try:
        clips = _element_clips(context, self.sub_index)  # type: ignore[attr-defined]
        rows = [(str(i), f"{i}: {clip_name(clip[0])}", clip[0]) for i, clip in enumerate(clips)]
    except Exception:
        log.exception("animation items failed")
        rows = []
    _animation_cache[:] = rows or [("-1", "(the model has no animations)", "")]
    return _animation_cache


class ANNO_OT_pick_animation(bpy.types.Operator):
    bl_idname = "anno.pick_animation"
    bl_label = "Pick Animation"
    bl_description = "Choose by name which animation of the target model this element plays (AnimationID)"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012
    bl_property = "animation"

    sub_index: IntProperty(name="Sub Element", default=-1)
    animation: EnumProperty(name="Animation", items=_animation_items)

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _asset_element(context) is not None

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        if not _element_clips(context, self.sub_index):
            self.report({"WARNING"}, "Set ModelID to a model with animations")
            return {"CANCELLED"}
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            clips = _element_clips(context, self.sub_index)
            if not self.animation.isdigit() or int(self.animation) >= len(clips):
                self.report({"WARNING"}, "Cannot set the animation")
                return {"CANCELLED"}
            fields = _asset_element(context).sub_elements[self.sub_index].fields
            set_scalar(fields, "AnimationID", FieldKind.INT, int(self.animation))
            if not bpy.app.background:  # a dialog needs a window
                _offer_end_time(context, self.sub_index)
            return {"FINISHED"}
        except Exception:
            log.exception("pick_animation failed")
            self.report({"ERROR"}, "Could not set the animation (see log)")
            return {"CANCELLED"}


def fitted_end_time(context: bpy.types.Context, sub_index: int) -> tuple[int, int] | None:
    """(current EndTime, EndTime at which the element's clip plays exactly once), None when unknown."""
    clips = _element_clips(context, sub_index)
    if not clips:
        return None
    fields = _asset_element(context).sub_elements[sub_index].fields
    values = {key: get_scalar(fields, key) for key in ("StartTime", "EndTime", "AnimationID")}
    position = field_int(values, "AnimationID")
    if not 0 <= position < len(clips):
        return None
    file, scale, _loops = clips[position]
    try:
        seconds = float(read_clip(file, ProjectService(context).file_system()).duration)
    except Exception as exc:
        log.warning("length of %s: %s", file, exc)
        return None
    if seconds <= 0:
        return None
    # the sequence's Speed scales element times and clip playback alike, so only the clip's Scale counts
    return field_int(values, "EndTime"), field_int(values, "StartTime") + round(seconds * scale * 1000)


def _offer_end_time(context: bpy.types.Context, sub_index: int) -> None:
    """Ask whether EndTime should follow the picked clip; silent when it already does."""
    try:
        times = fitted_end_time(context, sub_index)
        if times is not None and times[0] != times[1]:
            bpy.ops.anno.fit_end_time("INVOKE_DEFAULT", sub_index=sub_index, end_time=times[1])
    except Exception:
        log.exception("end time question failed")


class ANNO_OT_fit_end_time(bpy.types.Operator):
    bl_idname = "anno.fit_end_time"
    bl_label = "Set EndTime to Clip Length"
    bl_description = "Set this element's EndTime so that its animation plays exactly once"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    sub_index: IntProperty(name="Sub Element", default=-1)
    end_time: IntProperty(name="EndTime", default=0, min=0)

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _asset_element(context) is not None

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        return set(
            context.window_manager.invoke_props_dialog(
                self, title="Set EndTime to the clip's length?", confirm_text="Set EndTime"
            )
        )

    def draw(self, context: bpy.types.Context) -> None:
        data = _asset_element(context)
        if data is None or not 0 <= self.sub_index < len(data.sub_elements):
            return
        current = get_scalar(data.sub_elements[self.sub_index].fields, "EndTime", 0)
        self.layout.label(text=f"EndTime: {current} -> {self.end_time} ms")

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            data = _asset_element(context)
            if data is None or not 0 <= self.sub_index < len(data.sub_elements):
                self.report({"WARNING"}, "Cannot set EndTime")
                return {"CANCELLED"}
            set_scalar(data.sub_elements[self.sub_index].fields, "EndTime", FieldKind.INT, self.end_time)
            return {"FINISHED"}
        except Exception:
            log.exception("fit_end_time failed")
            self.report({"ERROR"}, "Could not set EndTime (see log)")
            return {"CANCELLED"}


class ANNO_OT_toggle_condition_bit(bpy.types.Operator):
    bl_idname = "anno.toggle_condition_bit"
    bl_label = "Toggle Condition Bit"
    bl_description = "Toggle one bit of a Conditions mask"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    key: StringProperty(name="Field", default="Conditions")
    sub_index: IntProperty(name="Sub Element", default=-1)
    bit: IntProperty(name="Bit", default=0, min=0, max=31)

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _element_data(context) is not None

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            found = _target(context, self.sub_index, self.key)
            if found is None:
                self.report({"WARNING"}, f"No field {self.key}")
                return {"CANCELLED"}
            item = found[1]
            value = (int(item.int_value) & 0xFFFFFFFF) ^ (1 << self.bit)
            item.int_value = value - (1 << 32) if value >= 1 << 31 else value  # IntProperty is signed 32 bit
            return {"FINISHED"}
        except Exception:
            log.exception("toggle_condition_bit failed")
            self.report({"ERROR"}, "Could not toggle the bit (see log)")
            return {"CANCELLED"}


class ANNO_OT_toggle_vector_component(bpy.types.Operator):
    bl_idname = "anno.toggle_vector_component"
    bl_label = "Toggle Vector Component"
    bl_description = "Add or remove one optional component of a vector field"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    key: StringProperty(name="Field")
    sub_index: IntProperty(name="Sub Element", default=-1)
    index: IntProperty(name="Component", default=0, min=0, max=3)

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _element_data(context) is not None

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            found = _target(context, self.sub_index, self.key)
            if found is None or self.index >= int(found[1].vector_len):
                self.report({"WARNING"}, f"Cannot toggle {self.key}[{self.index}]")
                return {"CANCELLED"}
            found[1].vector_mask = int(found[1].vector_mask) ^ (1 << self.index)
            refresh_light(context.active_object, context.scene)
            return {"FINISHED"}
        except Exception:
            log.exception("toggle_vector_component failed")
            self.report({"ERROR"}, "Could not toggle the component (see log)")
            return {"CANCELLED"}


MENU_ITEMS: tuple[MenuItem, ...] = ()
BPY_CLASSES = (
    ANNO_OT_add_field,
    ANNO_OT_fit_end_time,
    ANNO_OT_pick_animation,
    ANNO_OT_pick_sound,
    ANNO_OT_remove_field,
    ANNO_OT_remove_raw_tag,
    ANNO_OT_set_enum_field,
    ANNO_OT_toggle_condition_bit,
    ANNO_OT_toggle_vector_component,
)
REGISTER_PRIORITY = 30
