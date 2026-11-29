"""Description of a sequence sub-element to create (spec, scalar/ref fields, stored order)."""

from __future__ import annotations

from dataclasses import dataclass

from ..schema.field_spec import FieldKind


@dataclass(frozen=True, slots=True)
class NewSub:
    """``fields`` are ``(key, kind, value)``; REF fields have value ``None`` (unset); ``order`` is the "|" order."""

    spec: str
    list_key: str
    fields: tuple[tuple[str, FieldKind, object], ...]
    order: str
