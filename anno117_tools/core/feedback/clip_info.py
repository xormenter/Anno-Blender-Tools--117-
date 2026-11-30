"""What the simulation needs to know about one unit sequence."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ClipInfo:
    """``length`` in seconds of one play, ``root_speed`` in units/s of the clip's root motion (0 = walks in place),
    ``clip`` the ``.rdm`` data path the actor plays (``""`` when the unit has no clip for it)."""

    clip: str
    length: float
    root_speed: float = 0.0
    looped: bool = True
