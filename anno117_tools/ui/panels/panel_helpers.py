"""Helpers shared by the Anno panels: services, active element lookup, labels, optional operator buttons."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import bpy

from ...bridge import kinds
from ...bridge.mapping.mapper_registry import MapperRegistry
from ...bridge.services.project_service import ProjectService
from ...core.game_data.condition_catalog import ConditionCatalog
from ...core.materials.shader_catalog import ShaderCatalog
from ...core.schema.schema_registry import SchemaRegistry

if TYPE_CHECKING:
    from bpy.types import Context, Object, UILayout

log = logging.getLogger(__name__)

SERVICES_KEY = "anno117_panel_services"
_UNSIGNED_MASK = 0xFFFFFFFF


@dataclass(frozen=True, slots=True)
class PanelServices:
    """Read-only helpers the panels need; built once per game folder, not per redraw."""

    game_dir: str
    registry: SchemaRegistry
    mappers: MapperRegistry
    conditions: ConditionCatalog
    catalog: ShaderCatalog | None


def panel_services(context: Context) -> PanelServices:
    """Return the panel services of the session.

    They are cached in ``bpy.app.driver_namespace`` (Blender's per-session dictionary), not in module state,
    and rebuilt when the configured game folder changes. Building them never raises.
    """
    project = ProjectService(context)
    game = str(project.game_dir or "")
    namespace = bpy.app.driver_namespace
    cached = namespace.get(SERVICES_KEY)
    if isinstance(cached, PanelServices) and cached.game_dir == game:
        return cached
    conditions = ConditionCatalog.fallback()
    if project.game_dir is not None:
        try:
            conditions = ConditionCatalog.build(project.game_dir)
        except Exception:
            log.exception("condition catalog of %s failed", game)
    catalog: ShaderCatalog | None = None
    try:
        catalog = project.catalog()
    except Exception:
        log.exception("shader catalog of %s failed", game)
    services = PanelServices(game, project.registry(), project.mappers(), conditions, catalog)
    namespace[SERVICES_KEY] = services
    return services


def active_element_object(context: Context) -> Object | None:
    """The active object when it carries an Anno element (kind other than NONE), else None."""
    obj = getattr(context, "active_object", None)
    if obj is None or str(obj.anno.kind) == kinds.NONE:
        return None
    return obj  # type: ignore[no-any-return]


def find_asset_root(obj: Object | None) -> Object | None:
    """The ASSET root of ``obj`` (itself or the nearest ancestor), None outside an asset."""
    seen = 0
    while obj is not None and seen < 256:
        if str(obj.anno.kind) == kinds.ASSET:
            return obj
        obj = obj.parent
        seen += 1
    return None


def enum_label(registry: SchemaRegistry, enum: str, value: int | str) -> str:
    """Label of ``value`` in the schema enum ``enum``; the value itself when unknown."""
    try:
        for row_value, label, _description in registry.enum(enum):
            if row_value == value:
                return label
    except Exception:
        log.exception("enum %s lookup failed", enum)
    return str(value)


def has_operator(idname: str) -> bool:
    """True when the operator ``anno.<name>`` is registered (T29 may not have delivered it yet)."""
    prefix, _, name = idname.partition(".")
    return hasattr(bpy.types, f"{prefix.upper()}_OT_{name}")


def draw_operator(layout: UILayout, idname: str, *, text: str = "", icon: str = "NONE", **props: Any) -> bool:
    """Draw a button for ``idname`` with operator properties ``props``; nothing when it does not exist."""
    if not has_operator(idname):
        return False
    op = layout.operator(idname, text=text, icon=icon)
    for key, value in props.items():
        try:
            setattr(op, key, value)
        except (AttributeError, TypeError):
            log.warning("operator %s has no usable property %s", idname, key)
    return True


def draw_condition_bits(
    layout: UILayout, item: Any, conditions: ConditionCatalog, label: str = "Conditions", *, sub_index: int = -1
) -> None:
    """Row for a Conditions mask (09 section 4): the raw int plus the names of the set bits."""
    column = layout.column(align=True)
    if item.int_as_text:
        column.prop(item, "string_value", text=label)
        return
    column.prop(item, "int_value", text=label)
    names = [name for _bit, name in conditions.bits(int(item.int_value) & _UNSIGNED_MASK)]
    column.label(text=", ".join(names) if names else "(no condition bit set)", icon="DOT")
    if has_operator("anno.toggle_condition_bit"):
        value = int(item.int_value) & _UNSIGNED_MASK
        flow = column.column(align=True)
        for bit, name in conditions.items():
            draw_operator(
                flow,
                "anno.toggle_condition_bit",
                text=name,
                icon="CHECKBOX_HLT" if (value >> bit) & 1 else "CHECKBOX_DEHLT",
                key=str(item.name),
                sub_index=sub_index,
                bit=bit,
            )
