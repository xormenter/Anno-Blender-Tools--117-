"""Game catalogs for the feedback and sequence panels, loaded through ``ProjectService``."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

import bpy

from ...bridge.services.project_service import ProjectService
from ...core.game_data.asset_index import AssetIndex
from ...core.game_data.condition_catalog import ConditionCatalog
from ...core.game_data.sequence_catalog import SequenceCatalog
from ...core.infra.cache_directory import CacheDirectory

if TYPE_CHECKING:
    from bpy.types import Context

log = logging.getLogger(__name__)

CATALOGS_KEY = "anno117_panel_catalogs"
DATASETS_XML = ("data", "base", "config", "game", "datasets.xml")


@dataclass(frozen=True, slots=True)
class Catalogs:
    """The catalogs the panels label ids with; ``None`` entries mean the game data is unavailable."""

    game_dir: str
    assets: AssetIndex | None
    sequences: SequenceCatalog | None
    conditions: ConditionCatalog


def catalogs(context: Context) -> Catalogs:
    """The catalogs of the configured game folder.

    The data is read through ``ProjectService`` and cached as JSON in the cache folder. The loaded objects are kept
    in ``bpy.app.driver_namespace`` (Blender's per-session dictionary, not module state) until the game or cache
    folder changes or :func:`reset_catalogs` runs (the Reload Catalogs button retries failed loads). Never raises.
    """
    project = ProjectService(context)
    game = str(project.game_dir or "")
    key = (game, str(project.settings.cache_dir))
    namespace = bpy.app.driver_namespace
    cached = namespace.get(CATALOGS_KEY)
    if isinstance(cached, tuple) and len(cached) == 2 and cached[0] == key and isinstance(cached[1], Catalogs):
        return cached[1]
    assets: AssetIndex | None = None
    sequences: SequenceCatalog | None = None
    conditions = ConditionCatalog.fallback()
    if project.game_dir is not None:
        try:
            assets = project.asset_index()
        except Exception:
            log.exception("asset index of %s failed", game)
        xml = project.game_dir.joinpath(*DATASETS_XML)
        if xml.is_file():
            cache = CacheDirectory(project.settings.cache_dir).subdir("catalog") / "sequence_catalog.json"
            try:
                sequences = SequenceCatalog.load_or_build(xml, cache)
            except Exception:
                log.exception("sequence catalog of %s failed", xml)
        try:
            conditions = ConditionCatalog.build(project.game_dir)
        except Exception:
            log.exception("condition catalog of %s failed", game)
    result = Catalogs(game, assets, sequences, conditions)
    namespace[CATALOGS_KEY] = (key, result)
    return result


def reset_catalogs() -> None:
    """Forget the loaded catalogs; the next :func:`catalogs` call loads them again."""
    bpy.app.driver_namespace.pop(CATALOGS_KEY, None)
