"""Everything a rule may look at."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..domain.asset_document import ModelAsset
from ..schema.schema_registry import SchemaRegistry


@dataclass(frozen=True, slots=True)
class ValidationTarget:
    """One asset plus the export facts needed by the rules."""

    asset: ModelAsset
    registry: SchemaRegistry
    mod_root: Path | None
    game_dir: Path | None
    known_guids: frozenset[int] | None = None  # from AssetIndex when available
