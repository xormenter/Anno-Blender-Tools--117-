"""ANNO_PT_material: parameters of an Anno material grouped by the shader catalog."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge.error_log import report_error
from ...bridge.materials.preview_updater import refresh_material
from ...bridge.properties.field_access import find_field
from ...core.materials.material_schema import ShaderSchema
from ...core.schema.field_spec import FieldKind
from .catalog_widgets import draw_catalogs
from .field_drawer import draw_field_item
from .panel_helpers import draw_operator, panel_services

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50
_SHADER_ID = "ShaderID"
_HEADER_KEYS = (_SHADER_ID, "VertexFormat", "NumBonesPerVertex")
_META_KEYS = frozenset({"ConfigType", "Name", *_HEADER_KEYS})


def define_enabled(fields: Any, define: str | None) -> bool:
    """False when the texture's enable define is present and 0."""
    if not define:
        return True
    item = find_field(fields, define)
    return item is None or int(item.int_value) != 0


def group_fields(fields: Any, schema: ShaderSchema | None) -> tuple[list[tuple[str, list[str]]], list[str]]:
    """Split stored field names (stored order kept) into ``(section heading, names)`` groups and unused names."""
    names = [
        str(f.name) for f in fields if str(f.name) not in _META_KEYS and FieldKind(f.kind) is not FieldKind.HEADING
    ]
    if schema is None:
        return [], names
    headings: dict[str, str] = {}
    for heading, section in schema.active_sections():
        for param in section.params:
            headings.setdefault(param.name, heading)
    sections: dict[str, list[str]] = {}
    unused: list[str] = []
    for name in names:
        heading = headings.get(name)
        if heading is None:
            unused.append(name)
        else:
            sections.setdefault(heading, []).append(name)
    return list(sections.items()), unused


def refresh_after_edit(mat: Any, catalog: Any) -> None:
    """Rebuild the preview tree of ``mat`` (T19's depsgraph handler also does this when fields change)."""
    try:
        refresh_material(mat, catalog)
    except Exception:
        log.exception("preview refresh of material %s failed", getattr(mat, "name", "?"))


def _draw_param(layout: Any, fields: Any, name: str, schema: ShaderSchema | None, services: Any) -> None:
    item = find_field(fields, name)
    if item is None:
        return
    param = schema.param(name) if schema is not None else None
    column = layout.column(align=True)
    column.enabled = define_enabled(fields, param.enable_define if param is not None else None)
    label = param.label if param is not None and param.label else name
    if FieldKind(item.kind) is FieldKind.PATH:
        column.prop(item, "string_value", text=label)
        column.template_ID_preview(item, "image", open="image.open", rows=2, cols=4)
        if item.image is not None:
            draw_operator(column, "anno.export_texture", text="Export Texture...", image_name=item.image.name)
    else:
        draw_field_item(column, item, None, services.registry, label=label)


class ANNO_PT_material(bpy.types.Panel):
    bl_idname = "ANNO_PT_material"
    bl_label = "Anno Material"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "material"

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Shown for materials that carry an Anno MATERIAL element."""
        mat = getattr(context, "material", None)
        return mat is not None and bool(mat.anno.element.spec)

    def draw(self, context: Any) -> None:
        """Header fields, one collapsible box per shader section, then the unused parameters."""
        layout = self.layout
        mat = context.material
        try:
            draw_catalogs(layout, context, "shaders")
            services = panel_services(context)
            fields = mat.anno.element.fields
            for key in _HEADER_KEYS:
                item = find_field(fields, key)
                if item is not None:
                    draw_field_item(layout, item, None, services.registry)
            shader_item = find_field(fields, _SHADER_ID)
            schema = None
            if services.catalog is not None and shader_item is not None:
                schema = services.catalog.shader(int(shader_item.int_value))
            if schema is None:
                layout.label(text="No shader description available (game folder?)", icon="INFO")
            groups, unused = group_fields(fields, schema)
            for index, (heading, names) in enumerate(groups):
                header, body = layout.panel(f"anno_mat_{mat.name}_{index}", default_closed=False)
                header.label(text=heading)
                if body is not None:
                    for name in names:
                        _draw_param(body, fields, name, schema, services)
            if unused:
                header, body = layout.panel(f"anno_mat_unused_{mat.name}", default_closed=True)
                header.label(text="Parameters not used by this shader")
                if body is not None:
                    for name in unused:
                        _draw_param(body, fields, name, None, services)
        except Exception:
            report_error("material panel failed to draw", once=True, logger=log)
            layout.label(text="Material panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_material,)
