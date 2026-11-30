"""Resolves a unit asset GUID to its unit ``.cfg`` variations and picks one with a seeded RNG."""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence

from .asset_record import AssetRecord


class UnitResolver:
    """``resolve`` maps a GUID to its inherited ``AssetRecord`` (``None`` when unknown)."""

    def __init__(self, resolve: Callable[[int], AssetRecord | None]) -> None:
        self._resolve = resolve

    def unit_cfgs(self, guid: int) -> tuple[str, ...]:
        """The unit's variation ``.cfg`` paths, duplicates kept (they weigh more); ``()`` when unknown."""
        record = self._resolve(guid)
        if record is None or not record.variations:
            return ()
        return tuple(record.variations)

    def pick(self, guids: Sequence[tuple[int, int]], rng: random.Random) -> tuple[int, str]:
        """Uniformly pick one ``(guid, _)`` pair, then one of its variations; ``(0, "")`` for no pairs."""
        if not guids:
            return (0, "")
        guid = guids[rng.randrange(len(guids))][0]
        cfgs = self.unit_cfgs(guid)
        return (guid, cfgs[rng.randrange(len(cfgs))] if cfgs else "")
