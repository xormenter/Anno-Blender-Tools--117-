"""Benchmark of import / export phases on a synthetic, scalable asset (PLAN 10 sec. 1 budgets).

Run inside Blender (headless):
  blender -b --factory-startup --python-exit-code 1 -P tools/bench/bench_import_export.py -- [--models 20] [--files 300]
      [--tris 50000] [--out table.md]

The fixture is written to a temp game folder: one cfg with N MODEL parts (all sharing the tiny rdm fixture), M FILE
instances of one prop sub-cfg and a few other sub-files, plus ifo / fc. Timings are wall-clock seconds, best of one run
(the first import is the cold-library run, the second the warm one). The result is a Markdown table with the budgets.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

BUDGETS: dict[str, float] = {
    "register": 0.1,
    "import warm": 3.0,
    "import cold": 15.0,
    "export unchanged": 0.5,
    "export one changed mesh": 1.5,
}


def _bootstrap() -> float:
    """Repo root on sys.path, register the add-on; returns the register time in seconds."""
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root))
    for candidate in (root / ".blender-deps", root.parent.parent / "anno117-tools" / ".blender-deps"):
        if candidate.is_dir():
            sys.path.append(str(candidate))
            break
    import anno117_tools  # first import (numpy, ~150 modules) is a one-time Blender-startup cost, not register()

    start = time.perf_counter()
    anno117_tools.register()
    return time.perf_counter() - start


def write_fixture(game: Path, models: int, files: int) -> Path:
    """Write the synthetic building into ``game``; returns the main cfg path."""
    from anno117_tools.core.codecs.asset_reader import asset_files
    from anno117_tools.core.domain.asset_document import AssetDocument, FileType, FloatStyle, ModelAsset
    from anno117_tools.core.domain.data_path import DataPath
    from anno117_tools.core.domain.element import ChildList, Element, FieldValue
    from anno117_tools.core.schema.schema_registry import SchemaRegistry

    registry = SchemaRegistry.load_default()
    rdm_source = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "rdm" / "static_tri.rdm"

    def orientation(uid: str, pos: tuple[float, float, float]) -> Element:
        fields = (
            FieldValue("ConfigType", "ORIENTATION_TRANSFORM"),
            FieldValue("Conditions", 0),
            FieldValue("Position", pos),
            FieldValue("Rotation", (0.0, 0.0, 0.0, 1.0)),
            FieldValue("Scale", 1.0),
        )
        return Element(spec="ORIENTATION_TRANSFORM", uid=uid, fields=fields)

    def part(uid: str, spec: str, fields: tuple[FieldValue, ...], pos: tuple[float, float, float]) -> Element:
        head = (FieldValue("ConfigType", spec), *fields)
        order = ("ConfigType", *(f.key for f in fields), "Transformer")
        transformer = ChildList("Transformer", (orientation(uid + "t", pos),))
        return Element(spec=spec, uid=uid, fields=head, lists=(transformer,), order=order)

    def asset_of(path: str, main_lists: tuple[ChildList, ...]) -> ModelAsset:
        main = Element(
            spec="MAIN",
            uid="main",
            fields=(FieldValue("ConfigType", "MAIN"), FieldValue("Mass", 1.0)),
            lists=main_lists,
            order=("ConfigType", "Mass", *(lst.key for lst in main_lists)),
        )
        cfg = Element(spec="CFG_FILE", uid="cfg", lists=(ChildList("Config", (main,)),), order=("Config",))
        return ModelAsset(
            DataPath.of(path), AssetDocument(FileType.CFG, cfg, FloatStyle.FIXED6, b"\xef\xbb\xbf"), None, None
        )

    def write(asset: ModelAsset) -> None:
        for data_path, data in asset_files(asset, registry).items():
            out = game.joinpath(*data_path.text.split("/"))
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)

    rdm = "data/base/bench/tri.rdm"
    (game / "data" / "shaders").mkdir(parents=True, exist_ok=True)
    target = game.joinpath(*rdm.split("/"))
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(rdm_source, target)
    prop = asset_of(
        "data/base/bench/prop.cfg",
        (
            ChildList(
                "Models",
                (part("pm", "MODEL", (FieldValue("Name", "p"), FieldValue("FileName", rdm)), (0.0, 0.0, 0.0)),),
            ),
        ),
    )
    write(prop)
    sub_files = [
        part(
            f"f{i}",
            "FILE",
            (FieldValue("Name", f"prop{i}"), FieldValue("FileName", "data/base/bench/prop.cfg")),
            (float(i % 20), 0.0, float(i // 20)),
        )
        for i in range(files)
    ]
    model_items = [
        part(f"m{i}", "MODEL", (FieldValue("Name", f"model{i}"), FieldValue("FileName", rdm)), (float(i), 0.0, 0.0))
        for i in range(models)
    ]
    main = asset_of(
        "data/base/bench/building.cfg", (ChildList("Models", tuple(model_items)), ChildList("Files", tuple(sub_files)))
    )
    write(main)
    return game / "data" / "base" / "bench" / "building.cfg"


def _clear(root: Any) -> None:
    import bpy

    for obj in [root, *root.children_recursive]:
        bpy.data.objects.remove(obj)


def _grid(tris: int) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    """A flat grid with about ``tris`` triangles."""
    n = max(1, int((tris / 2) ** 0.5))
    verts = [(x * 0.01, 0.0, y * 0.01) for y in range(n + 1) for x in range(n + 1)]
    faces: list[tuple[int, int, int]] = []
    for y in range(n):
        for x in range(n):
            a = y * (n + 1) + x
            faces += [(a, a + 1, a + n + 1), (a + 1, a + n + 2, a + n + 1)]
    return verts, faces


def run(models: int, files: int, tris: int) -> dict[str, float | str]:
    """Run all measurements; values are seconds, or a note when a step failed."""
    import bpy

    results: dict[str, float | str] = {"register": _bootstrap()}
    from anno117_tools.bridge.services.export_service import ExportService
    from anno117_tools.bridge.services.import_service import ImportService

    work = Path(tempfile.mkdtemp(prefix="anno_bench_"))
    game, mod = work / "game", work / "mod"
    mod.mkdir()
    os.environ["ANNO117_GAME_DIR"] = str(game)
    os.environ["ANNO117_CACHE_DIR"] = str(work / "cache")
    try:
        cfg = write_fixture(game, models, files)
        bpy.context.scene.anno_project.mod_root = str(mod)
        start = time.perf_counter()
        root = ImportService(bpy.context).import_now(cfg)
        results["import cold"] = time.perf_counter() - start
        _clear(root)
        start = time.perf_counter()
        root = ImportService(bpy.context).import_now(cfg)
        results["import warm"] = time.perf_counter() - start
        service = ExportService(bpy.context)
        service.export_now(root, target_root=work / "first")
        start = time.perf_counter()
        service.export_now(root, target_root=work / "second")
        results["export unchanged"] = time.perf_counter() - start
        mesh_obj = next(
            o
            for o in root.children_recursive
            if o.type == "MESH" and o.data.get("anno_placeholder") is None and len(o.data.vertices)
        )
        verts, faces = _grid(tris)
        mesh_obj.data.clear_geometry()
        mesh_obj.data.from_pydata(verts, [], faces)
        mesh_obj.data.update()
        start = time.perf_counter()
        try:
            report = service.export_now(root, target_root=work / "third")
            results["export one changed mesh"] = time.perf_counter() - start
            results["rdm written"] = f"{sum(1 for p in report.written if p.suffix == '.rdm')} ({faces.__len__()} tris)"
        except Exception as exc:
            results["export one changed mesh"] = f"failed: {type(exc).__name__}: {exc}"
    finally:
        bpy.context.scene.anno_project.mod_root = ""
        shutil.rmtree(work, ignore_errors=True)
    return results


def render(results: dict[str, float | str], models: int, files: int) -> str:
    """Markdown table: measured vs budget."""
    lines = [
        f"Fixture: {models} models, {files} FILE instances",
        "",
        "| operation | measured | budget | ok |",
        "|---|---|---|---|",
    ]
    for name, budget in BUDGETS.items():
        value = results.get(name, "n/a")
        if isinstance(value, float):
            lines.append(f"| {name} | {value:.3f} s | < {budget} s | {'yes' if value < budget else 'NO'} |")
        else:
            lines.append(f"| {name} | {value} | < {budget} s | NO |")
    if "rdm written" in results:
        lines.append(f"\nrdm files written in the changed-mesh export: {results['rdm written']}")
    return "\n".join(lines) + "\n"


def main() -> None:
    """Entry point (arguments after ``--``)."""
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=int, default=20)
    parser.add_argument("--files", type=int, default=300)
    parser.add_argument("--tris", type=int, default=50_000)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    table = render(run(args.models, args.files, args.tris), args.models, args.files)
    if args.out:
        args.out.write_text(table, encoding="utf-8")
    sys.stdout.write(table)


if __name__ == "__main__":
    main()
