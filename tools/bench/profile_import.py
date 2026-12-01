"""Profile one cold-cache import of a real game cfg (cProfile + per-phase timings + library-build counters).

Run inside Blender (headless), from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P tools/bench/profile_import.py -- \
      [--cfg <absolute cfg path>] [--game-dir <game folder>] [--cache-dir <short folder, wiped first>] \
      [--out <folder for prof.out / summary.txt>] [--top 40] [--warm]

Defaults: the Anno 117 residence_tier04_estate05 cfg, the configured game_dir (tools/dev_paths.py),
``<tmp>/anno_prof_cache``
as cache folder (wiped first = cold library). Keep the cache path SHORT: the cache embeds the full data path and
Windows fails above 260 characters. ``--warm`` imports a second time without wiping the cache.
The wiped cache folder is deleted afterwards. Results: ``summary.txt`` (timings, top cumulative functions) and
``prof.out`` (pstats dump) in ``--out``. Use ``python -m pstats prof.out`` to dig deeper.
"""

from __future__ import annotations

import argparse
import cProfile
import os
import pstats
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, for tools.dev_paths
from tools.dev_paths import add_game_dir_argument, bootstrap_blender

DEFAULT_CFG = "data/base/graphics/roman/buildings/residences/residence_tier04_estate05/residence_tier04_estate05.cfg"


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cfg", default=None, help="absolute cfg path (default: DEFAULT_CFG in the game folder)")
    add_game_dir_argument(parser, "--game-dir")
    parser.add_argument("--cache-dir", default=str(Path(tempfile.gettempdir()) / "anno_prof_cache"))
    parser.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "anno_prof_out"))
    parser.add_argument("--top", type=int, default=40)
    parser.add_argument("--warm", action="store_true")
    return parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])


def main() -> None:
    args = _args()
    bootstrap_blender()
    cache, out = Path(args.cache_dir), Path(args.out)
    shutil.rmtree(cache, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    os.environ["ANNO117_GAME_DIR"] = str(args.game_dir)
    os.environ["ANNO117_CACHE_DIR"] = str(cache)

    import bpy

    import anno117_tools
    from anno117_tools.bridge.services.import_service import ImportService

    start = time.perf_counter()
    anno117_tools.register()
    lines = [f"register {time.perf_counter() - start:.2f} s"]
    cfg = Path(args.cfg) if args.cfg else args.game_dir / DEFAULT_CFG
    runs = [("cold", True)] + ([("warm", False)] if args.warm else [])
    profile = cProfile.Profile()
    for label, first in runs:
        if not first:
            for obj in list(bpy.data.objects):
                bpy.data.objects.remove(obj)
        start = time.perf_counter()
        profile.enable()
        ImportService(bpy.context).import_now(cfg)
        profile.disable()
        lines.append(f"import {label} {time.perf_counter() - start:.2f} s (cProfile on)")
    lines.append(
        f"objects {len(bpy.data.objects)} meshes {len(bpy.data.meshes)} "
        f"materials {len(bpy.data.materials)} images {len(bpy.data.images)}"
    )
    profile.dump_stats(str(out / "prof.out"))
    log = cache / "log" / "anno117_tools.log"
    if log.is_file():
        text = log.read_text(encoding="utf-8", errors="replace")
        marker = f"import {cfg}: phase timings"
        at = text.find(marker)
        if at >= 0:
            lines += ["", *text[at : at + 600].splitlines()[:11]]
        lines += ["", *(line for line in text.splitlines() if "worker" in line and "started" in line)]
        lines.append(f"ERROR lines in log: {text.count(' ERROR ')}")
    stream = out / "summary.txt"
    with stream.open("w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n\n")
        pstats.Stats(profile, stream=handle).sort_stats("cumulative").print_stats(args.top)
    print("\n".join(lines))
    print(f"summary: {stream}")
    shutil.rmtree(cache, ignore_errors=True)


main()
