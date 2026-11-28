"""Names of the 32 render-condition bits used by cfg ``Conditions`` masks."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from ..errors import ReadError

log = logging.getLogger(__name__)

RENDER_CONDITION_LUA = Path("data/script/types/generated/datasets/render_condition.lua")
BIT_COUNT = 32

# R3 section 2.5: bit index -> name, used when the game's Lua file is missing.
_FALLBACK_NAMES: tuple[str, ...] = (
    "ColorTransform",
    "PhysicsTransform",
    "DestructionTransform",
    "Selected",
    "Unselected",
    "Common01",
    "Common02",
    "Common03",
    "Common04",
    "Common05",
    "Common06",
    "Common07",
    "Common08",
    "Common09",
    "Common10",
    "Common11",
    "SkyDay",
    "EffectShield",
    "EffectRepair",
    "EffectStun",
    "EffectBurn",
    "ShowWarningLights",
    "Riot",
    "RiotSpecial01",
    "NoInhabitants",
    "Ruin",
    "Irrigated",
    "GroundDecalDefault",
    "GroundDecalVariation",
    "Electricity",
    "Common12",
    "EnableShipWave",
)

_ENTRY = re.compile(r"^\s*([A-Za-z][A-Za-z0-9_]*)\s*=\s*(-?\d+)\s*,?\s*$")


class ConditionCatalog:
    """Maps render-condition bit indexes to names."""

    def __init__(self, names: dict[int, str]) -> None:
        """Create the catalog from ``bit -> name``."""
        self._names: dict[int, str] = dict(names)

    @staticmethod
    def build(game_dir: Path) -> ConditionCatalog:
        """Read ``render_condition.lua`` (``bit n`` = Lua value n) from the game folder.

        Bits 30 and 31 (``Common12``, ``EnableShipWave``) come from the fallback table when the Lua file lacks them.
        A missing or empty Lua file falls back to :meth:`fallback` with a warning.

        Raises:
            ReadError: the file exists but cannot be read.
        """
        lua = game_dir / RENDER_CONDITION_LUA
        if not lua.is_file():
            log.warning("render_condition.lua not found in %s, using the built-in table", game_dir)
            return ConditionCatalog.fallback()
        try:
            text = lua.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise ReadError(f"cannot read render_condition.lua: {exc}", path=str(lua)) from exc
        names: dict[int, str] = {}
        for line in text.splitlines():
            match = _ENTRY.match(line)
            if match is None:
                continue
            name, value = match.group(1), int(match.group(2))
            if 0 <= value < BIT_COUNT and name != "Count":
                names[value] = name
        if not names:
            log.warning("no render conditions parsed from %s, using the built-in table", lua)
            return ConditionCatalog.fallback()
        for bit in (30, 31):
            names.setdefault(bit, _FALLBACK_NAMES[bit])
        return ConditionCatalog(names)

    @staticmethod
    def fallback() -> ConditionCatalog:
        """Return the built-in table of all 32 bits."""
        return ConditionCatalog(dict(enumerate(_FALLBACK_NAMES)))

    def name(self, bit: int) -> str:
        """Return the name of ``bit``, or ``"bit N"`` when unknown."""
        return self._names.get(bit, f"bit {bit}")

    def bits(self, value: int) -> list[tuple[int, str]]:
        """Return the set bits of a mask as ``(bit, name)`` pairs, read as an unsigned 32-bit value."""
        unsigned = value & 0xFFFFFFFF
        return [(bit, self.name(bit)) for bit in range(BIT_COUNT) if (unsigned >> bit) & 1]

    def items(self) -> list[tuple[int, str]]:
        """Return all known bits as ``(bit, name)`` pairs, ordered by bit."""
        return sorted(self._names.items())
