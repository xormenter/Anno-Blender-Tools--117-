"""Catalog of all shaders built from the game's ``data/shaders/{materials,fx}`` at runtime."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ..domain.data_path import DataPath
from ..errors import AnnoError
from ..vfs.file_source import FileSource
from .fx_source_reader import read_effect
from .fxm_parser import parse_fxm
from .material_schema import MaterialDescription, ShaderSchema

log = logging.getLogger(__name__)

CACHE_VERSION = 1
MATERIALS_DIR = "data/shaders/materials"
FX_DIR = "data/shaders/fx"

# ShaderID -> effect (R2 section 1.2, plus ids unused by vanilla from the toolbox shader cache). ID 3, 10, 13, 15-17
# are unknown to Anno 117.
SHADER_EFFECTS: dict[int, str] = {
    0: "cloth",
    1: "decal_pbr",
    2: "decal_terrain",
    4: "model_volume_cutout",
    5: "model_cutout",
    6: "model_decal",
    7: "model_water",
    8: "model_pbr",
    9: "model_frame_cycle",
    11: "model_skin",
    12: "model_hair",
    14: "model_icon",
    18: "model_lowpoly",
    19: "model_street",
    20: "model_vat2",
    21: "model_grass",
    22: "model_plant",
    23: "model_tree",
    24: "model_terrain",
    25: "model_vat3",
    26: "model_ocean_decal",
    27: "model_tree_experimental",
    28: "model_tech_artist_example",
    29: "model_tech_artist_01",
    30: "model_tech_artist_02",
    31: "model_tech_artist_03",
    32: "model_tech_artist_04",
}


class ShaderCatalog:
    """ShaderID -> :class:`ShaderSchema`. Build once per game build, cache as JSON."""

    def __init__(
        self,
        shaders: dict[int, ShaderSchema],
        unresolved: tuple[tuple[int, str], ...] = (),
    ) -> None:
        self._shaders = dict(shaders)
        self._unresolved = unresolved

    @staticmethod
    def build(fs: FileSource) -> ShaderCatalog:
        """Parse ``data/shaders/materials/*.fxm`` and the effects of :data:`SHADER_EFFECTS` from ``fs``."""
        by_name: dict[str, MaterialDescription] = {}
        for path in fs.iter_files(DataPath.of(MATERIALS_DIR), ".fxm"):
            try:
                mat = parse_fxm(fs.read(path).decode("latin-1"))
            except Exception:
                log.exception("cannot parse material description %s", path)
                continue
            if mat.name in by_name:
                log.warning("duplicate material description %s in %s", mat.name, path)
            by_name[mat.name] = MaterialDescription(mat.name, path.text, mat.options, mat.sections)

        shaders: dict[int, ShaderSchema] = {}
        unresolved: list[tuple[int, str]] = []
        for shader_id, effect in SHADER_EFFECTS.items():
            fx_path = DataPath.of(f"{FX_DIR}/{effect}.fx")
            if not fs.exists(fx_path):
                log.warning("effect file missing for shader %d: %s", shader_id, fx_path)
                continue
            try:
                fx = read_effect(fs.read(fx_path).decode("latin-1"))
            except Exception:
                log.exception("cannot read effect %s", fx_path)
                continue
            descs: list[tuple[MaterialDescription, tuple[str, ...]]] = []
            for ref in fx.material_refs:
                desc = by_name.get(ref.name)
                if desc is None:
                    log.warning("shader %d (%s): MaterialRef %s has no .fxm", shader_id, effect, ref.name)
                    unresolved.append((shader_id, ref.name))
                    continue
                descs.append((desc, ref.options))
            shaders[shader_id] = ShaderSchema(shader_id, effect, tuple(descs))
        return ShaderCatalog(shaders, tuple(unresolved))

    @staticmethod
    def load_or_build(fs: FileSource, cache_file: Path, game_fingerprint: str) -> ShaderCatalog:
        """Load the JSON cache when its fingerprint matches, else build and (best effort) rewrite it."""
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            if data.get("version") == CACHE_VERSION and data.get("fingerprint") == game_fingerprint:
                return ShaderCatalog.from_json(data["catalog"])
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AnnoError):
            log.warning("shader catalog cache %s is unusable, rebuilding", cache_file, exc_info=True)
        catalog = ShaderCatalog.build(fs)
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            payload = {"version": CACHE_VERSION, "fingerprint": game_fingerprint, "catalog": catalog.to_json()}
            cache_file.write_text(json.dumps(payload), encoding="utf-8")
        except OSError:
            log.warning("cannot write shader catalog cache %s", cache_file, exc_info=True)
        return catalog

    def shader(self, shader_id: int) -> ShaderSchema | None:
        """The schema of ``shader_id`` or None when unknown."""
        return self._shaders.get(shader_id)

    def shader_ids(self) -> tuple[int, ...]:
        """All known ShaderIDs, ascending."""
        return tuple(sorted(self._shaders))

    def unresolved_refs(self) -> tuple[tuple[int, str], ...]:
        """(shader_id, material name) of MaterialRefs without an ``.fxm`` at build time."""
        return self._unresolved

    def effect_for_headings(self, headings: Iterable[str]) -> int | None:
        """Best ShaderID for a heading set (Jaccard similarity, ties to the lowest id); None without overlap."""
        wanted = set(headings)
        best: tuple[float, int] | None = None
        for shader_id in self.shader_ids():
            have = set(self._shaders[shader_id].headings())
            common = len(wanted & have)
            if common == 0:
                continue
            score = common / len(wanted | have)
            if best is None or score > best[0]:
                best = (score, shader_id)
        return None if best is None else best[1]

    def to_json(self) -> dict[str, Any]:
        """Serialise (descriptions are stored once and referenced by name)."""
        descs: dict[str, Any] = {}
        shaders: list[dict[str, Any]] = []
        for sid in self.shader_ids():
            schema = self._shaders[sid]
            refs: list[list[Any]] = []
            for desc, enabled in schema.descriptions:
                descs.setdefault(desc.name, desc.to_json())
                refs.append([desc.name, list(enabled)])
            shaders.append({"shader_id": sid, "effect": schema.effect, "refs": refs})
        return {"descriptions": descs, "shaders": shaders, "unresolved": [list(u) for u in self._unresolved]}

    @staticmethod
    def from_json(data: dict[str, Any]) -> ShaderCatalog:
        """Inverse of :meth:`to_json`."""
        descs = {n: MaterialDescription.from_json(d) for n, d in data["descriptions"].items()}
        shaders: dict[int, ShaderSchema] = {}
        for s in data["shaders"]:
            pairs = tuple((descs[name], tuple(opts)) for name, opts in s["refs"])
            shaders[int(s["shader_id"])] = ShaderSchema(int(s["shader_id"]), s["effect"], pairs)
        unresolved = tuple((int(i), str(n)) for i, n in data.get("unresolved", []))
        return ShaderCatalog(shaders, unresolved)
