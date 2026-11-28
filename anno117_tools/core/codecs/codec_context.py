"""Options and callbacks of one decode or encode run of the element codec."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from ..domain.asset_document import FloatStyle
from ..domain.uid import new_uid


def _no_index(list_key: str, uid: str) -> int | None:
    return None


def _no_name(uid: str) -> tuple[str, int | None] | None:
    return None


@dataclass
class DecodeContext:
    """Decode options. ``lenient_shape`` (IFO) ignores node shape and whitespace; CFG/FC keep odd nodes raw."""

    float_style: FloatStyle = FloatStyle.SHORTEST
    uid_factory: Callable[[], str] = new_uid
    stats: dict[str, int] = field(default_factory=dict)  # counters for reports
    lenient_shape: bool = False

    def count(self, key: str, amount: int = 1) -> None:
        """Increase the counter ``key`` in ``stats``."""
        self.stats[key] = self.stats.get(key, 0) + amount


@dataclass
class EncodeContext:
    """Encode options. ``ref_index``/``ref_name`` are set by the reference pass (T17)."""

    float_style: FloatStyle = FloatStyle.SHORTEST
    ref_index: Callable[[str, str], int | None] = _no_index  # (ref_list, target uid) -> index
    ref_name: Callable[[str], tuple[str, int | None] | None] = _no_name  # NAME_REF uid -> (Name, Id)
    empty_when_blank: bool = False  # IFO: blank elements become <i />
