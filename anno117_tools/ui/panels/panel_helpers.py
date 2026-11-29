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


def draw_operator(
    layout: UILayout, idname: str, *, text: str = "", icon: str = "NONE", depress: bool = False, **props: Any
) -> bool:
    """Draw a button for ``idname`` with operator properties ``props``; nothing when it does not exist."""
    if not has_operator(idname):
        return False
    op = layout.operator(idname, text=text, icon=icon, depress=depress)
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
    column.label(text=", ".join(names) if names else "(no condition bit set, always applies)", icon="DOT")
    if not has_operator("anno.toggle_condition_bit"):
        return
    value = int(item.int_value) & _UNSIGNED_MASK
    header, body = layout.panel(f"anno_bits_{item.as_pointer()}", default_closed=True)
    header.label(text="Edit bits")
    if body is None:
        return
    grid = body.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
    for bit, name in conditions.items():
        draw_operator(
            grid,
            "anno.toggle_condition_bit",
            text=name,
            depress=bool((value >> bit) & 1),
            key=str(item.name),
            sub_index=sub_index,
            bit=bit,
        )


MATCH_ICON = "STRIP_COLOR_04"  # green
NO_MATCH_ICON = "STRIP_COLOR_09"  # grey


def condition_tip(spec: str, mask: int, active: int, conditions: ConditionCatalog, *, drives: bool | None) -> str:
    """Tooltip text explaining whether a transformer applies under the asset's active condition state."""
    from ...bridge.mapping.condition_state import VISIBILITY, matches

    names = ", ".join(name for _bit, name in conditions.bits(mask)) or "none"
    state = ", ".join(name for _bit, name in conditions.bits(active)) or "base state, no bit on"
    if mask == 0:
        head = "Green: no condition bits, so this entry always applies (base)."
    elif matches(spec, mask, active):
        rule = "one of its bits is on" if spec == VISIBILITY else "all of its bits are on"
        head = f"Green: matches the active condition state, {rule}."
    else:
        rule = "none of its bits is on" if spec == VISIBILITY else "not all of its bits are on"
        head = f"Grey: does not match the active condition state, {rule}."
    tail = ""
    if drives is True and spec == "ORIENTATION_TRANSFORM":
        tail = " It is the last matching ORIENTATION, so it places the object; moves are written into it."
    elif drives is True:
        tail = f" It is the last matching {spec}, so it is the active one of its type."
    elif drives is False and matches(spec, mask, active):
        tail = f" A later {spec} in the list also matches and wins."
    if spec != VISIBILITY:
        tail += "\nEach transformer type applies on its own, so one of every type can be active at once."
    return f"{head}{tail}\nThis entry: {names}.\nActive state (Asset panel): {state}."


def draw_condition_match(
    layout: UILayout,
    spec: str,
    mask: int,
    active: int,
    conditions: ConditionCatalog,
    *,
    text: str,
    drives: bool | None = None,
) -> None:
    """A label-like row, green when the entry matches the active state, with a tooltip explaining why."""
    from ...bridge.mapping.condition_state import matches

    icon = MATCH_ICON if matches(spec, mask, active) else NO_MATCH_ICON
    tip = condition_tip(spec, mask, active, conditions, drives=drives)
    if not has_operator("anno.condition_info"):
        layout.label(text=text, icon=icon)
        return
    row = layout.row()
    row.emboss = "NONE"
    op = row.operator("anno.condition_info", text=text, icon=icon)
    op.tip = tip
