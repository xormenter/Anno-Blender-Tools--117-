"""MenuItem: one operator entry of an Anno menu (docs/architecture.md)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MenuItem:
    """``menu`` is one of ``ADD``, ``IMPORT``, ``EXPORT``, ``OBJECT_CONTEXT``; entries are sorted by ``order``.

    Only ``OBJECT_CONTEXT`` uses the filters: ``kinds`` are the kinds of the active object the entry is shown for
    (empty: all), ``hide_unavailable`` drops it instead of greying it out when the operator's poll fails."""

    menu: str
    operator: str
    text: str
    icon: str = "NONE"
    order: int = 50
    kinds: tuple[str, ...] = ()
    hide_unavailable: bool = False
