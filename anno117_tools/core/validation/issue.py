from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class Severity(IntEnum):
    INFO = 0
    WARNING = 1
    ERROR = 2


@dataclass(frozen=True, slots=True)
class Issue:
    severity: Severity
    code: str  # stable id, e.g. "ref.dangling"
    message: str
    element_uid: str | None = None
    path: str | None = None  # file or data path concerned
    fix_id: str | None = None  # key into the bridge fix-it registry
