"""Kitbash check: copy all parts of two vanilla assets into a new asset, export, re-import, compare.

Run inside Blender:
  blender -b --factory-startup --python-exit-code 1 -P tools/kitbash_test.py -- --game <dir> [--seed 117]
      [--a <rel cfg>] [--b <rel cfg>] [--pairs 3] [--report out.md]

Two vanilla cfgs are picked (seeded, small, with a few parts) unless ``--a`` / ``--b`` are given. Every part of both
(everything below the asset root) is copied with ``copy_to_asset`` into a new asset, the asset is exported to a temp mod
folder, imported again from there, and every element of the sources (fields, raw fragments, sub-elements; uids and
references aside) must exist in the re-imported kitbash at least as often as in the sources.
"""

from __future__ import annotations

import argparse
import logging
import os
import random
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

log = logging.getLogger("kitbash_test")
SKIP_SPECS = {"CFG_FILE", "IFO_FILE", "FC_FILE", "MAIN"}
REGENERATED_PREFIXES = ("IFO_BoundingBox", "IFO_MeshBoundingBox")  # bounds are recomputed at export
SINGLETON_PREFIXES = ("IFO_FeedbackArea", "IFO_BuildBlocker")  # one per asset: two sources cannot both survive


def _bootstrap() -> None:
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root))
    for candidate in (root / ".blender-deps", root.parent.parent / "anno117-tools" / ".blender-deps"):
        if candidate.is_dir():
            sys.path.append(str(candidate))
            break
    import anno117_tools

    anno117_tools.register()


def signature(element: Any) -> tuple[Any, ...]:
    """Canonical content of an element: no uid, references reduced to a marker, floats rounded to 4 decimals."""
    from anno117_tools.core.domain.element import ElementRef

    def canon(value: Any) -> Any:
        if isinstance(value, ElementRef):
            return "<ref>"
        if isinstance(value, float):
            return round(value, 4) + 0.0
        if isinstance(value, tuple):
            return tuple(canon(v) for v in value)
        return value

    fields = tuple(sorted((f.key, canon(f.value)) for f in element.fields if f.key != "ConfigType"))
    lists = tuple(
        sorted((lst.key, tuple(sorted(map(repr, (signature(i) for i in lst.items))))) for lst in element.lists)
    )
    return (element.spec, fields, tuple(r.data for r in element.raw), lists, element.text)


def element_signatures(asset: Any) -> Counter[str]:
    """Multiset of the signatures of every element of the asset (cfg, ifo, fc), roots and MAIN excluded."""
    found: Counter[str] = Counter()
    for document in (asset.graphics, asset.info, asset.feedback):
        if document is None:
            continue
        stack = [document.root]
        while stack:
            element = stack.pop()
            if element.spec not in SKIP_SPECS and not element.spec.startswith(
                REGENERATED_PREFIXES + SINGLETON_PREFIXES
            ):
                found[repr(signature(element))] += 1
            for child_list in element.lists:
                stack.extend(child_list.items)
    return found


def extract(root: Any) -> Any:
    """Extract the ModelAsset of an imported asset root the way the export does."""
    import bpy

    from anno117_tools.bridge.mapping.asset_mapper import AssetMapper
    from anno117_tools.bridge.mapping.extract_context import ExtractContext
    from anno117_tools.bridge.services.project_service import ProjectService

    project = ProjectService(bpy.context)
    ctx = ExtractContext(
        registry=project.registry(),
        mappers=project.mappers(),
        settings=project.settings,
        depsgraph=bpy.context.evaluated_depsgraph_get(),
    )
    return AssetMapper().extract_asset(root, ctx)


def pick_pairs(game: Path, seed: int, pairs: int) -> list[tuple[str, str]]:
    """Seeded pairs of small cfgs below data/base/graphics (cheap to import, several parts)."""
    files = [
        p.relative_to(game).as_posix()
        for p in (game / "data" / "base" / "graphics").rglob("*.cfg")
        if not any(s in p.as_posix() for s in ("units", "wildlife", "crowd", "animals", "skins"))
        if 8_000 < p.stat().st_size < 120_000
    ]
    files.sort()
    rng = random.Random(seed)
    rng.shuffle(files)
    return [(files[2 * i], files[2 * i + 1]) for i in range(pairs)]


def _write_empty_asset(work: Path) -> Path:
    """An empty cfg (one default MAIN) in the temp mod folder; importing it gives a clean asset root."""
    from anno117_tools.bridge.mapping.new_elements import new_main_element
    from anno117_tools.core.codecs.asset_reader import asset_files
    from anno117_tools.core.domain.asset_document import AssetDocument, FileType, FloatStyle, ModelAsset
    from anno117_tools.core.domain.data_path import DataPath
    from anno117_tools.core.domain.element import ChildList, Element
    from anno117_tools.core.schema.schema_registry import SchemaRegistry

    registry = SchemaRegistry.load_default()
    cfg = Element(
        spec="CFG_FILE", uid="cfg", lists=(ChildList("Config", (new_main_element(registry),)),), order=("Config",)
    )
    path = DataPath.of("data/base/kitbash/kitbash.cfg")
    asset = ModelAsset(path, AssetDocument(FileType.CFG, cfg, FloatStyle.FIXED6, b"\xef\xbb\xbf"), None, None)
    for data_path, data in asset_files(asset, registry).items():
        out = work.joinpath(*data_path.text.split("/"))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
    return work.joinpath(*path.text.split("/"))


def kitbash(game: Path, rel_a: str, rel_b: str, work: Path) -> list[str]:
    """Run one kitbash; returns the list of problems (empty = every element survived)."""
    import bpy

    from anno117_tools.bridge.services.copy_service import copy_to_asset
    from anno117_tools.bridge.services.export_service import ExportService
    from anno117_tools.bridge.services.import_service import ImportService

    bpy.context.scene.anno_project.mod_root = str(work)
    imports = ImportService(bpy.context)
    root_a, root_b = imports.import_now(game / rel_a), imports.import_now(game / rel_b)
    sources = element_signatures(extract(root_a)) + element_signatures(extract(root_b))
    target = imports.import_now(_write_empty_asset(work))
    copy_to_asset([*root_a.children, *root_b.children], target)
    report = ExportService(bpy.context).export_now(target, target_root=work)
    cfg = work / "data" / "base" / "kitbash" / "kitbash.cfg"
    problems = [f"issue {i.code}: {i.message}" for i in report.issues]
    if not cfg.is_file():
        return [*problems, "kitbash cfg not written"]
    again = imports.import_now(cfg)
    result = element_signatures(extract(again))
    missing = sources - result
    for signature_text, count in missing.most_common(20):
        problems.append(f"missing x{count}: {signature_text[:300]}")
    log.info("%s + %s: %d source elements, %d missing", rel_a, rel_b, sum(sources.values()), sum(missing.values()))
    return problems


def main() -> int:
    """Entry point (arguments after ``--``); returns 0 when every pair survived."""
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, default=None)
    parser.add_argument("--seed", type=int, default=117)
    parser.add_argument("--a", default=None)
    parser.add_argument("--b", default=None)
    parser.add_argument("--pairs", type=int, default=3)
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args(argv)
    game = args.game or Path(os.environ["ANNO117_GAME_DIR"])
    os.environ["ANNO117_GAME_DIR"] = str(game)
    _bootstrap()
    pairs = [(args.a, args.b)] if args.a and args.b else pick_pairs(game, args.seed, args.pairs)
    lines = ["# Kitbash test", ""]
    failed = False
    for rel_a, rel_b in pairs:
        work = Path(tempfile.mkdtemp(prefix="anno_kit_"))
        try:
            problems = kitbash(game, rel_a, rel_b, work)
        except Exception as exc:
            log.exception("kitbash of %s + %s failed", rel_a, rel_b)
            problems = [f"{type(exc).__name__}: {exc}"]
        finally:
            shutil.rmtree(work, ignore_errors=True)
        failed = failed or bool(problems)
        lines.append(f"- {'FAIL' if problems else 'PASS'} `{rel_a}` + `{rel_b}`")
        lines += [f"    - {p}" for p in problems]
    text = "\n".join(lines) + "\n"
    if args.report:
        args.report.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 1 if failed else 0


if __name__ == "__main__":
    code = main()
    if "bpy" in sys.modules:
        sys.stdout.flush()
    sys.exit(code)
