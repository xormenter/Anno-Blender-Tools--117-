"""One sequence of a unit ``.cfg``."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class UnitSequence:
    """``clips`` are ``(rdm data path, Speed, Looped)`` per animation track element, in file order."""

    sequence_id: int
    clips: tuple[tuple[str, float, bool], ...] = ()

    @property
    def primary(self) -> tuple[str, float, bool] | None:
        """The first animation clip, ``None`` when the sequence animates nothing."""
        return self.clips[0] if self.clips else None
