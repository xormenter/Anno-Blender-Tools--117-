"""DepsUpdate: the part of a depsgraph update the subscribers use."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class DepsUpdate:
    """The updated (evaluated) ID and whether its transform changed."""

    id: Any
    is_updated_transform: bool = False
