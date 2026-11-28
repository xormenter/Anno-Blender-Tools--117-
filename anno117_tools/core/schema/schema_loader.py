"""Helper functions that read schema JSON files, merge overlays and build ElementSpec objects.

This module holds functions only. The public entry point is SchemaRegistry, which calls these.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..domain.asset_document import FileType
from ..errors import SchemaError
from .element_spec import ElementSpec
from .field_spec import FieldKind, FieldSpec, VectorStyle
from .list_spec import ListSpec

SCHEMA_VERSION = 1
ELEMENT_ATTRIBUTES = frozenset({"entries", "tag", "config_type", "keep_order", "help"})
OVERLAY_ELEMENT_ATTRIBUTES = ("tag", "config_type", "keep_order", "help")
FIELD_ATTRIBUTES = frozenset(
    {
        "field",
        "kind",
        "components",
        "style",
        "optional",
        "default",
        "enum",
        "ref_list",
        "ref_id_field",
        "path_role",
        "bool_words",
        "help",
        "min",
        "max",
    }
)
LIST_ATTRIBUTES = frozenset({"list", "container", "item_tag", "item_specs", "ordered"})
OVERLAY_CONTROL_ATTRIBUTES = frozenset({"after", "remove"})


def read_json(path: Path) -> dict[str, Any]:
    """Read one schema JSON object and check its schema_version.

    Raises SchemaError naming the file when it cannot be read, is not JSON, is not an object
    or has an unsupported schema_version.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SchemaError(f"cannot read schema file: {exc}", path=str(path)) from exc
    try:
        doc: Any = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SchemaError(f"invalid JSON: {exc}", path=str(path)) from exc
    if not isinstance(doc, dict):
        raise SchemaError("schema file must contain a JSON object", path=str(path))
    version = doc.get("schema_version")
    if version != SCHEMA_VERSION:
        raise SchemaError(
            f"unsupported schema_version {version!r}, expected {SCHEMA_VERSION}",
            path=str(path),
        )
    return doc


def load_enums(path: Path | None) -> dict[str, tuple[tuple[int | str, str, str], ...]]:
    """Load enums.json into name -> ((value, label, description), ...). Missing file gives {}."""
    if path is None or not path.exists():
        return {}
    doc = read_json(path)
    raw_enums = doc.get("enums", {})
    if not isinstance(raw_enums, dict):
        raise SchemaError("'enums' must be an object", path=str(path))
    result: dict[str, tuple[tuple[int | str, str, str], ...]] = {}
    for name, rows in raw_enums.items():
        if not isinstance(rows, list):
            raise SchemaError(f"enum {name}: rows must be a list", path=str(path))
        result[name] = tuple(_enum_row(name, row, path) for row in rows)
    return result


def merge_overlay(base: dict[str, Any], overlay: dict[str, Any], path: Path) -> dict[str, Any]:
    """Merge an overlay document onto a base document and return the merged document.

    Per element: tag/config_type/keep_order/help replace the base value. Entries are matched by
    their field/list key: given attributes replace individually. Unmatched entries are inserted
    after the entry named by "after" (or appended). {"remove": true} deletes a matched entry.
    Overlay elements missing from the base are added. Inputs are not mutated.
    """
    merged: dict[str, Any] = dict(base)
    for key in ("file_type", "root"):
        if key in overlay:
            merged[key] = overlay[key]
    base_elements = _elements_of(base, path)
    overlay_elements = _elements_of(overlay, path)
    merged_elements: dict[str, Any] = dict(base_elements)
    for name, overlay_element in overlay_elements.items():
        start = merged_elements.get(name, {"entries": []})
        merged_elements[name] = _merge_element(name, start, overlay_element, path)
    merged["elements"] = merged_elements
    return merged


def parse_document(doc: dict[str, Any], path: Path) -> tuple[FileType, str, dict[str, ElementSpec]]:
    """Turn one (already merged) schema document into file type, root name and element specs."""
    try:
        file_type = FileType(doc.get("file_type"))
    except ValueError as exc:
        raise SchemaError("file_type must be CFG, IFO or FC", path=str(path)) from exc
    root = doc.get("root")
    if not isinstance(root, str) or not root:
        raise SchemaError("root must name an element", path=str(path))
    elements = _elements_of(doc, path)
    specs = {name: parse_element(name, obj, path) for name, obj in elements.items()}
    return file_type, root, specs


def parse_element(name: str, obj: Any, path: Path) -> ElementSpec:
    """Build the ElementSpec of one element object. Entry order becomes ElementSpec.order."""
    if not isinstance(obj, dict):
        raise _error(path, name, "element must be an object")
    unknown = set(obj) - ELEMENT_ATTRIBUTES
    if unknown:
        raise _error(path, name, f"unknown attributes {sorted(unknown)}")
    tag = obj.get("tag", "")
    config_type = obj.get("config_type")
    keep_order = obj.get("keep_order", False)
    help_text = obj.get("help", "")
    if (
        not isinstance(tag, str)
        or (config_type is not None and not isinstance(config_type, str))
        or not isinstance(keep_order, bool)
        or not isinstance(help_text, str)
    ):
        raise _error(path, name, "tag, config_type, keep_order or help has the wrong type")
    entries = obj.get("entries", [])
    if not isinstance(entries, list):
        raise _error(path, name, "'entries' must be a list")
    fields: list[FieldSpec] = []
    lists: list[ListSpec] = []
    order: list[str] = []
    for entry in entries:
        try:
            if not isinstance(entry, dict):
                raise ValueError("entry must be an object")
            if ("field" in entry) == ("list" in entry):
                raise ValueError("entry needs exactly one of 'field' or 'list'")
            if "field" in entry:
                field = _parse_field(entry)
                fields.append(field)
                order.append(field.key)
            else:
                list_spec = _parse_list(entry)
                lists.append(list_spec)
                order.append(list_spec.key)
        except (TypeError, ValueError, KeyError) as exc:
            raise _error(path, name, f"bad entry: {exc}") from exc
    return ElementSpec(
        name=name,
        tag=tag,
        config_type=config_type,
        fields=tuple(fields),
        lists=tuple(lists),
        order=tuple(order),
        keep_order=keep_order,
        help=help_text,
    )


def _elements_of(doc: dict[str, Any], path: Path) -> dict[str, Any]:
    elements = doc.get("elements", {})
    if not isinstance(elements, dict):
        raise SchemaError("'elements' must be an object", path=str(path))
    return elements


def _merge_element(name: str, base_element: Any, overlay_element: Any, path: Path) -> dict[str, Any]:
    if not isinstance(base_element, dict) or not isinstance(overlay_element, dict):
        raise _error(path, name, "element must be an object")
    result: dict[str, Any] = dict(base_element)
    for attribute in OVERLAY_ELEMENT_ATTRIBUTES:
        if attribute in overlay_element:
            result[attribute] = overlay_element[attribute]
    entries: list[dict[str, Any]] = [dict(entry) for entry in base_element.get("entries", [])]
    inserted_after: dict[str, str] = {}
    for overlay_entry in overlay_element.get("entries", []):
        if not isinstance(overlay_entry, dict):
            raise _error(path, name, "overlay entry must be an object")
        try:
            _apply_overlay_entry(entries, overlay_entry, inserted_after)
        except ValueError as exc:
            raise _error(path, name, f"overlay: {exc}") from exc
    result["entries"] = entries
    return result


def _apply_overlay_entry(
    entries: list[dict[str, Any]],
    overlay_entry: dict[str, Any],
    inserted_after: dict[str, str],
) -> None:
    kind, name = _entry_name(overlay_entry)
    index = _find_entry(entries, kind, name)
    if overlay_entry.get("remove") is True:
        if index < 0:
            raise ValueError(f"'remove' names unknown entry {name!r}")
        del entries[index]
        return
    attributes = {k: v for k, v in overlay_entry.items() if k not in OVERLAY_CONTROL_ATTRIBUTES}
    if index >= 0:
        entries[index].update(attributes)
        return
    anchor = overlay_entry.get("after")
    if anchor is None:
        entries.append(attributes)
        return
    if not isinstance(anchor, str):
        raise ValueError("'after' must be a string")
    target = inserted_after.get(anchor, anchor)
    position = _find_any(entries, target)
    if position < 0:
        raise ValueError(f"'after' names unknown entry {anchor!r}")
    entries.insert(position + 1, attributes)
    inserted_after[anchor] = name


def _entry_name(entry: dict[str, Any]) -> tuple[str, str]:
    if "field" in entry:
        return "field", str(entry["field"])
    if "list" in entry:
        return "list", str(entry["list"])
    raise ValueError("entry needs 'field' or 'list'")


def _find_entry(entries: list[dict[str, Any]], kind: str, name: str) -> int:
    for index, entry in enumerate(entries):
        if kind in entry and entry[kind] == name:
            return index
    return -1


def _find_any(entries: list[dict[str, Any]], name: str) -> int:
    for index, entry in enumerate(entries):
        if entry.get("field") == name or entry.get("list") == name:
            return index
    return -1


def _parse_field(entry: dict[str, Any]) -> FieldSpec:
    unknown = set(entry) - FIELD_ATTRIBUTES
    if unknown:
        raise ValueError(f"unknown field attributes {sorted(unknown)}")
    default = entry.get("default")
    if isinstance(default, list):
        default = tuple(default)
    return FieldSpec(
        key=_required_str(entry, "field"),
        kind=FieldKind(entry.get("kind")),
        components=_str_tuple(entry.get("components", []), "components"),
        vector_style=VectorStyle(entry.get("style", VectorStyle.NONE.value)),
        optional=_bool(entry, "optional", True),
        default=default,
        enum=_opt_str(entry, "enum"),
        ref_list=_opt_str(entry, "ref_list"),
        ref_id_field=_opt_str(entry, "ref_id_field"),
        path_role=_opt_str(entry, "path_role"),
        bool_words=_bool(entry, "bool_words", False),
        help=_str(entry, "help", ""),
        min=_opt_float(entry, "min"),
        max=_opt_float(entry, "max"),
    )


def _parse_list(entry: dict[str, Any]) -> ListSpec:
    unknown = set(entry) - LIST_ATTRIBUTES
    if unknown:
        raise ValueError(f"unknown list attributes {sorted(unknown)}")
    return ListSpec(
        key=_required_str(entry, "list"),
        container=_bool(entry, "container", False),
        item_tag=_required_str(entry, "item_tag"),
        item_specs=_str_tuple(entry.get("item_specs"), "item_specs"),
        ordered=_bool(entry, "ordered", True),
    )


def _enum_row(name: str, row: Any, path: Path) -> tuple[int | str, str, str]:
    if not (
        isinstance(row, list)
        and len(row) == 3
        and isinstance(row[0], (int, str))
        and isinstance(row[1], str)
        and isinstance(row[2], str)
    ):
        raise SchemaError(
            f"enum {name}: row must be [value, label, description], got {row!r}",
            path=str(path),
        )
    return row[0], row[1], row[2]


def _required_str(entry: dict[str, Any], key: str) -> str:
    value = entry.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"'{key}' must be a non-empty string")
    return value


def _opt_str(entry: dict[str, Any], key: str) -> str | None:
    value = entry.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"'{key}' must be a string")
    return value


def _str(entry: dict[str, Any], key: str, default: str) -> str:
    value = entry.get(key, default)
    if not isinstance(value, str):
        raise ValueError(f"'{key}' must be a string")
    return value


def _bool(entry: dict[str, Any], key: str, default: bool) -> bool:
    value = entry.get(key, default)
    if not isinstance(value, bool):
        raise ValueError(f"'{key}' must be true or false")
    return value


def _opt_float(entry: dict[str, Any], key: str) -> float | None:
    value = entry.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"'{key}' must be a number")
    return float(value)


def _str_tuple(value: Any, key: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"'{key}' must be a list of strings")
    return tuple(value)


def _error(path: Path, element: str | None, message: str) -> SchemaError:
    prefix = f"element {element}: " if element else ""
    return SchemaError(f"{prefix}{message}", path=str(path))
