"""Blender-side worker of ``roundtrip_corpus.py --blender``.

Run: ``blender -b --factory-startup --python-exit-code 1 -P tools/blender_roundtrip_worker.py -- --list files.txt
--out result.json [--game DIR] [--force-rdm N]``. For every listed cfg data path (relative to the game folder) the
asset is imported with ImportService and exported with ExportService into a fresh temp mod folder (Blender data only).
cfg/ifo/fc bytes are compared with the game files via ``compare_bytes``. The JSON result is a list of rows
``{path, kind, level, seconds, differences, error, rdm_written}``; ``kind`` ``forced`` rows are the forced rdm
re-exports (touch a vertex and move it back, then compare the decoded geometry).
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for tools.dev_paths
from typing import Any

from tools.dev_paths import bootstrap_blender, game_dir, require

log = logging.getLogger("blender_roundtrip_worker")
SIBLINGS = (".cfg", ".ifo", ".fc")


def _bootstrap() -> None:
    """Put the repo root (and .blender-deps) on sys.path and register the add-on."""
    bootstrap_blender()
    import anno117_tools

    anno117_tools.register()


def _clear(root: Any) -> None:
    import bpy

    for obj in [root, *root.children_recursive]:
        bpy.data.objects.remove(obj)


def _compare(original: bytes, written: bytes) -> tuple[str, list[str]]:
    from anno117_tools.core.tagtree.tree_compare import CompareLevel, compare_bytes

    result = compare_bytes(original, written)
    diffs = [f"{d.path}: {d.message}" for d in result.differences if d.level >= CompareLevel.EQUIVALENT]
    return result.level.name, diffs[:10]


def _rdm_equal(original: bytes, written: bytes) -> str | None:
    """None when the decoded geometry is equal, else a short reason."""
    import numpy as np

    from anno117_tools.core.geometry.rdm_mesh_reader import read_rdm_meshes

    a, b = read_rdm_meshes(original).meshes, read_rdm_meshes(written).meshes
    if len(a) != len(b):
        return f"mesh count {len(a)} != {len(b)}"
    for index, (ma, mb) in enumerate(zip(a, b, strict=True)):
        if ma.arrays.positions.shape != mb.arrays.positions.shape:
            return f"mesh {index}: vertex count differs"
        if not np.allclose(ma.arrays.positions, mb.arrays.positions, atol=1e-5):
            return f"mesh {index}: positions differ"
        if not np.array_equal(ma.arrays.corner_vertex, mb.arrays.corner_vertex):
            return f"mesh {index}: triangles differ"
    return None


def _forced_reexport(cfg: Path, game: Path, rel: str, mod: Path) -> dict[str, Any]:
    """Import again, touch one vertex of the first plain mesh and move it back, export, compare geometry."""
    import bpy

    from anno117_tools.bridge.services.export_service import ExportService
    from anno117_tools.bridge.services.import_service import ImportService

    row: dict[str, Any] = {"path": rel, "kind": "forced", "level": "SKIPPED", "differences": [], "error": ""}
    root = ImportService(bpy.context).import_now(cfg)
    try:
        meshes = [
            o
            for o in root.children_recursive
            if o.type == "MESH" and not o.data.get("anno_placeholder") and len(o.data.vertices) and not o.vertex_groups
        ]
        if not meshes:
            return row
        # Forces a rewrite. Multi-mesh source rdms come back as one merged mesh (docs/known-issues.md): a written
        # rdm differing from such a source is expected.
        vertex = meshes[0].data.vertices[0]
        original = vertex.co.copy()
        vertex.co.x += 0.5
        vertex.co = original
        meshes[0].data.update()
        report = ExportService(bpy.context).export_now(root, target_root=mod)
        row["level"] = "IDENTICAL"
        for path in report.written:
            if path.suffix != ".rdm":
                continue
            written = mod.joinpath(*path.text.split("/")).read_bytes()
            source = game.joinpath(*path.text.split("/"))
            if source.is_file():
                reason = _rdm_equal(source.read_bytes(), written)
                if reason:
                    row["level"] = "DIFFERENT"
                    row["differences"].append(f"{path.text}: {reason}")
    except Exception as exc:
        log.exception("forced re-export of %s failed", rel)
        row["level"], row["error"] = "ERROR", f"{type(exc).__name__}: {exc}"
    finally:
        _clear(root)
    return row


def run_batch(game: Path, files: list[str], force_rdm: int = 0) -> list[dict[str, Any]]:
    """Round-trip each cfg of ``files`` through Blender; never raises."""
    import bpy

    from anno117_tools.bridge.services.export_service import ExportService
    from anno117_tools.bridge.services.import_service import ImportService

    rows: list[dict[str, Any]] = []
    work = Path(tempfile.mkdtemp(prefix="anno_rt_"))
    forced = 0
    try:
        for number, rel in enumerate(files):
            mod = work / f"m{number}"
            mod.mkdir()
            bpy.context.scene.anno_project.mod_root = str(mod)
            start = time.perf_counter()
            root = None
            try:
                root = ImportService(bpy.context).import_now(game / rel)
                report = ExportService(bpy.context).export_now(root, target_root=mod)
            except Exception as exc:
                log.exception("round trip of %s failed", rel)
                rows.append(
                    {
                        "path": rel,
                        "kind": "cfg",
                        "level": "ERROR",
                        "seconds": time.perf_counter() - start,
                        "differences": [],
                        "error": f"{type(exc).__name__}: {exc}",
                        "rdm_written": 0,
                    }
                )
                continue
            finally:
                if root is not None:
                    _clear(root)
            seconds = time.perf_counter() - start
            rdm_written = sum(1 for p in report.written if p.suffix == ".rdm")
            for suffix in SIBLINGS:
                src = (game / rel).with_suffix(suffix)
                if not src.is_file():
                    continue
                out = mod.joinpath(*rel.split("/")).with_suffix(suffix)
                if not out.is_file():
                    result: dict[str, Any] = {"level": "DIFFERENT", "differences": ["not exported"]}
                else:
                    level, diffs = _compare(src.read_bytes(), out.read_bytes())
                    result = {"level": level, "differences": diffs}
                rows.append(
                    {
                        "path": Path(rel).with_suffix(suffix).as_posix(),
                        "kind": suffix[1:],
                        "seconds": seconds,
                        "error": "",
                        "rdm_written": rdm_written,
                        **result,
                    }
                )
            if forced < force_rdm:
                forced_row = _forced_reexport(game / rel, game, rel, work / f"f{number}")
                if forced_row["level"] != "SKIPPED":
                    forced += 1
                forced_row["seconds"] = 0.0
                rows.append(forced_row)
            shutil.rmtree(mod, ignore_errors=True)
    finally:
        bpy.context.scene.anno_project.mod_root = ""
        shutil.rmtree(work, ignore_errors=True)
    return rows


def main() -> None:
    """Parse the arguments after ``--``, run the batch, write the JSON file."""
    import argparse

    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--game", type=Path, default=None, help="default: the configured game_dir")
    parser.add_argument("--force-rdm", type=int, default=0)
    args = parser.parse_args(argv)
    game = require(args.game or game_dir(), "game_dir")
    os.environ["ANNO117_GAME_DIR"] = str(game)
    _bootstrap()
    files = [line.strip() for line in args.list.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = run_batch(game, files, args.force_rdm)
    args.out.write_text(json.dumps(rows), encoding="utf-8")


if __name__ == "__main__":
    main()
