"""One flattened ``sub_elements`` entry with its index."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class SubNode:
    """One entry of the flattened ``sub_elements`` collection with its index."""

    index: int
    spec: str
    list_key: str
    parent: int
    data: Any  # AnnoSubElement
