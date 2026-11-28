"""anno.add_field, anno.remove_field, anno.remove_raw_tag: edit the field set of the active element (M12)."""

import logging

import bpy
from bpy.props import EnumProperty, IntProperty, StringProperty

from ...bridge.mapping.new_elements import default_value, has_default
from ...bridge.properties.field_access import set_scalar, set_vector
from ...core.schema.field_spec import FieldKind, FieldSpec
from ..menus.menu_item import MenuItem
from .context_helpers import schema_registry

log = logging.getLogger(__name__)

_ORDER_SEP = "|"
_SCALAR_KINDS = (FieldKind.INT, FieldKind.BOOL, FieldKind.FLOAT, FieldKind.STRING, FieldKind.PATH)
_item_cache: list[tuple[str, str, str]] = []


def _element_data(context: bpy.types.Context) -> bpy.types.bpy_struct | None:
    obj = context.active_object
    if obj is None or not obj.anno.element.spec:
        return None
    return obj.anno.element  # type: ignore[no-any-return]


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


MENU_ITEMS: tuple[MenuItem, ...] = ()
BPY_CLASSES = (ANNO_OT_add_field, ANNO_OT_remove_field, ANNO_OT_remove_raw_tag)
REGISTER_PRIORITY = 30
