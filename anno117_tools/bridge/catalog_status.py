"""CatalogStatus: the loading state of one game catalog."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class CatalogPhase(str, Enum):
    IDLE = "idle"
    LOADING = "loading"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class CatalogStatus:
    """Phase of a catalog; ``error`` is the short reason of a FAILED one."""

    phase: CatalogPhase = CatalogPhase.IDLE
    error: str = ""
