"""Merge an element's stored entry order with the schema order (docs/architecture.md)."""

from __future__ import annotations

from ..domain.element import RAW_PREFIX, Element
from ..schema.element_spec import ElementSpec


def present_entries(element: Element) -> list[str]:
    """Entry ids that exist in ``element``: field keys, list keys (non-empty, or empty but in order), ``~n``."""
    ids = [item.key for item in element.fields]
    stored = set(element.order)
    ids += [lst.key for lst in element.lists if lst.items or lst.key in stored]
    ids += [f"{RAW_PREFIX}{index}" for index in range(len(element.raw))]
    return ids


def resolve_entry_order(element: Element, spec: ElementSpec) -> list[str]:
    """Return the entry ids of ``element`` in write order.

    Ids in ``element.order`` that still exist keep their order. Present entries missing from it are
    inserted right after the closest preceding present schema entry (at the front when there is none).
    Raw fragments not referenced and entries unknown to the schema are appended at the end.
    """
    present = present_entries(element)
    present_set = set(present)
    result: list[str] = []
    for entry in element.order:
        if entry in present_set and entry not in result:
            result.append(entry)
    placed = set(result)
    schema = list(spec.order)
    for index, entry in enumerate(schema):
        if entry not in present_set or entry in placed:
            continue
        position = 0
        for before in reversed(schema[:index]):
            if before in placed:
                position = result.index(before) + 1
                break
        result.insert(position, entry)
        placed.add(entry)
    for entry in present:
        if entry not in placed:
            result.append(entry)
            placed.add(entry)
    return result
