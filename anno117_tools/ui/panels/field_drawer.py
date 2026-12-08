"""Schema-driven drawing of AnnoElementData (01 section 7). Panels call these, they never write domain logic."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import bpy

from ...bridge.mapping.condition_state import (
    TRANSFORMER_LIST,
    VISIBILITY,
    active_of,
    conditions_of,
    transformer_subs,
    winners,
)
from ...bridge.properties.field_access import find_field
from ...core.game_data.condition_catalog import ConditionCatalog
from ...core.infra.text_escape import unescape
from ...core.schema.element_spec import ElementSpec
from ...core.schema.field_spec import FieldKind, FieldSpec
from ...core.schema.schema_registry import SchemaRegistry
from .panel_helpers import draw_condition_bits, draw_condition_match, draw_operator, enum_label

if TYPE_CHECKING:
    from bpy.types import UILayout

    from ...bridge.properties.element_data import AnnoElementData

log = logging.getLogger(__name__)

_MAX_RAW_LINES = 6
_CONDITIONS_KEY = "Conditions"


def raw_preview_lines(escaped: str) -> list[str]:
    """Readable lines of one escaped raw fragment: unescaped, CR LF turned into line breaks."""
    try:
        text = unescape(escaped).decode("latin-1")
    except ValueError:
        return [escaped]
    return [line for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n") if line.strip()] or [""]


def draw_field_item(
    layout: UILayout,
    item: Any,
    spec: FieldSpec | None,
    registry: SchemaRegistry,
    *,
    label: str | None = None,
    conditions: ConditionCatalog | None = None,
    sub_index: int = -1,
) -> None:
    """Draw one AnnoFieldItem by its kind. ``spec`` (optional) adds enum labels and the Conditions row."""
    kind = FieldKind(item.kind)
    text = label or str(item.name)
    if kind is FieldKind.HEADING:
        layout.label(text=text, icon="DISCLOSURE_TRI_DOWN")
        return
    if spec is not None and spec.key == _CONDITIONS_KEY and kind is FieldKind.INT and conditions is not None:
        draw_condition_bits(layout, item, conditions, text, sub_index=sub_index)
        return
    row = layout.row(align=True)
    if kind in (FieldKind.INT, FieldKind.BOOL):
        if item.int_as_text:
            row.prop(item, "string_value", text=text)
        else:
            if spec is not None and spec.enum:
                shown = enum_label(registry, spec.enum, int(item.int_value))
                if not draw_operator(
                    row,
                    "anno.set_enum_field",
                    text=f"{text}: {shown}",
                    icon="DOWNARROW_HLT",
                    key=str(item.name),
                    sub_index=sub_index,
                ):
                    row.prop(item, "int_value", text=f"{text} ({shown})")
            else:
                row.prop(item, "int_value", text=text)
    elif kind is FieldKind.FLOAT:
        row.prop(item, "float_value", text=text)
    elif kind is FieldKind.VECTOR:
        _draw_vector(row, item, spec, text, sub_index)
    elif kind in (FieldKind.REF, FieldKind.NAME_REF):
        row.prop(item, "ref_object", text=text)
        if item.ref_unresolved:
            row.label(text=f"unresolved: {item.ref_unresolved_name or item.ref_unresolved_index}", icon="ERROR")
    elif kind is FieldKind.BINARY:
        row.label(text=f"{text}: binary, {len(str(item.string_value))} chars (read only)")
    elif kind is FieldKind.PATH and spec is not None and spec.path_role == "texture":
        row.prop(item, "string_value", text=text)
        row.prop(item, "image", text="")
    else:
        row.prop(item, "string_value", text=text)


def _draw_vector(row: UILayout, item: Any, spec: FieldSpec | None, text: str, sub_index: int = -1) -> None:
    components = spec.components if spec is not None else ()
    mask = int(item.vector_mask)
    row.label(text=text)
    for index in range(int(item.vector_len)):
        name = components[index] if index < len(components) else str(index)
        if (mask >> index) & 1:
            row.prop(item, "vector_value", index=index, text=name)
        else:
            if not draw_operator(
                row,
                "anno.toggle_vector_component",
                text=f"{name}: -",
                key=str(item.name),
                sub_index=sub_index,
                index=index,
            ):
                row.label(text=f"{name}: -")


def draw_element(
    layout: UILayout,
    data: AnnoElementData,
    spec: ElementSpec,
    *,
    hidden: frozenset[str],
    registry: SchemaRegistry,
    conditions: ConditionCatalog | None = None,
    sub_index: int = -1,
) -> None:
    """Draw the present fields of ``data`` in spec order, skipping ``hidden`` keys (native-backed fields).

    Optional spec fields that are absent are offered through ``anno.add_field``; a failing field is shown as a
    placeholder line and drawing continues.
    """
    column = layout.column(align=True)
    missing: list[str] = []
    for fspec in spec.fields:
        if fspec.key in hidden:
            continue
        item = find_field(data.fields, fspec.key)
        if item is None:
            if fspec.kind is not FieldKind.HEADING:
                missing.append(fspec.key)
            continue
        try:
            draw_field_item(column, item, fspec, registry, conditions=conditions, sub_index=sub_index)
        except Exception:
            log.exception("field %s of %s (uid %s) failed to draw", fspec.key, spec.name, data.uid)
            column.label(text=f"{fspec.key}: cannot be drawn", icon="ERROR")
    if missing:
        box = layout.box()
        box.label(text="Absent optional fields")
        flow = box.column(align=True)
        for key in missing:
            draw_operator(flow, "anno.add_field", text=f"Add {key}", icon="ADD", field=key)
    draw_raw(layout, data)


def draw_sub_elements(
    layout: UILayout,
    data: AnnoElementData,
    registry: SchemaRegistry,
    *,
    hidden: frozenset[str] = frozenset(),
    conditions: ConditionCatalog | None = None,
    only_lists: frozenset[str] | None = None,
    dedicated: frozenset[str] = frozenset(),
) -> None:
    """Draw the flattened sub-element tree as collapsible read-only trees with editable scalar fields.

    Sub-elements whose spec is in ``dedicated`` have their own panel and are replaced by one count label.
    """
    subs = data.sub_elements
    owner = data.id_data
    active = active_of(owner) if isinstance(owner, bpy.types.Object) else 0
    tops = [s.as_pointer() for s in transformer_subs(data)]
    won = {tops[p] for p in winners(data, active).values()}
    children: dict[int, list[int]] = {}
    for index, sub in enumerate(subs):
        children.setdefault(int(sub.parent), []).append(index)

    skipped: dict[str, int] = {}

    def draw_level(parent_layout: UILayout, parent: int, depth: int) -> None:
        for index in children.get(parent, ()):
            sub = subs[index]
            if sub.spec in dedicated:
                if parent == -1:
                    skipped[str(sub.spec)] = skipped.get(str(sub.spec), 0) + 1
                continue
            if parent == -1 and only_lists is not None and sub.list_key not in only_lists:
                continue
            header, body = parent_layout.panel(f"anno_sub_{data.uid}_{index}", default_closed=depth > 0)
            if sub.list_key == TRANSFORMER_LIST and conditions is not None and sub.fields.get(_CONDITIONS_KEY):
                drives = None if sub.spec == VISIBILITY else sub.as_pointer() in won
                text = f"{sub.list_key}: {sub.spec}" + ("  (active)" if drives else "")
                draw_condition_match(
                    header, str(sub.spec), conditions_of(sub), active, conditions, text=text, drives=drives
                )
            else:
                header.label(text=f"{sub.list_key}: {sub.spec}")
            if body is None:
                continue
            try:
                spec = registry.spec(sub.spec)
                draw_element(body, sub, spec, hidden=hidden, registry=registry, conditions=conditions, sub_index=index)  # type: ignore[arg-type]
            except Exception:
                log.exception("sub-element %s (%s) failed to draw", sub.uid, sub.spec)
                body.label(text=f"{sub.spec}: cannot be drawn", icon="ERROR")
            if depth < 16:
                draw_level(body, index, depth + 1)

    draw_level(layout, -1, 0)
    for spec, count in skipped.items():
        layout.label(text=f"{count} {spec.lower()}{'s' if count != 1 else ''} → Anno Animation tab", icon="INFO")


def draw_raw(layout: UILayout, data: AnnoElementData) -> None:
    """Advanced foldout listing the raw fragments (read-only preview) with a remove button per row."""
    if len(data.raw) == 0:
        return
    header, body = layout.panel(f"anno_raw_{data.uid}", default_closed=True)
    header.label(text=f"Advanced: {len(data.raw)} raw fragment(s)")
    if body is None:
        return
    for index, fragment in enumerate(data.raw):
        box = body.box()
        row = box.row()
        column = row.column(align=True)
        for line in raw_preview_lines(str(fragment.data))[:_MAX_RAW_LINES]:
            column.label(text=line)
        draw_operator(row, "anno.remove_raw_tag", text="", icon="X", index=index)
