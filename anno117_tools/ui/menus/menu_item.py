"""MenuItem: one operator entry of an Anno menu (tasks/01 Section 8)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MenuItem:
    """``menu`` is one of ``ADD``, ``IMPORT``, ``EXPORT``, ``OBJECT_CONTEXT``; entries are sorted by ``order``."""

    menu: str
    operator: str
    text: str
    icon: str = "NONE"
    order: int = 50
