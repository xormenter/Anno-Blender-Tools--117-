"""Corpus check: write_tree(read_tree(b)) == b over game files.

Usage (repo root, PYTHONPATH=.):
  python tools/tagtree_roundtrip.py --game <dir> --types cfg,ifo,fc --sample N --seed S
"""

from __future__ import annotations

import argparse
import logging
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for tools.dev_paths
from anno117_tools.core.tagtree.tag_reader import read_tree
from anno117_tools.core.tagtree.tag_writer import write_tree
from tools.dev_paths import add_game_dir_argument

log = logging.getLogger("tagtree_roundtrip")


def collect(game: Path, ext: str) -> list[Path]:
    """All files with the extension below ``game``, sorted for a reproducible sample."""
    return sorted(game.rglob(f"*.{ext}"))


def check(path: Path) -> str | None:
    """Return None when the file round-trips, else a short failure description."""
    data = path.read_bytes()
    try:
        out = write_tree(read_tree(data))
    except Exception as exc:  # report and continue with the next file
        return f"exception {type(exc).__name__}: {exc}"
    if out == data:
        return None
    first = next((k for k, (a, b) in enumerate(zip(out, data, strict=False)) if a != b), min(len(out), len(data)))
    return f"mismatch at byte {first} (in {len(data)} bytes, out {len(out)} bytes)"


def main(argv: list[str] | None = None) -> int:
    """Entry point; returns 0 when there are no mismatches."""
    parser = argparse.ArgumentParser(description=__doc__)
    add_game_dir_argument(parser)
    parser.add_argument("--types", default="cfg,ifo,fc")
    parser.add_argument("--sample", type=int, default=200, help="files per type, 0 = all")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    rng = random.Random(args.seed)
    failures: list[str] = []
    for ext in args.types.split(","):
        files = collect(args.game, ext.strip())
        if args.sample and len(files) > args.sample:
            files = rng.sample(files, args.sample)
        start = time.perf_counter()
        bad = 0
        for path in files:
            problem = check(path)
            if problem is not None:
                bad += 1
                failures.append(f"{path}: {problem}")
        log.info("%s: %d files, %d mismatches, %.1f s", ext, len(files), bad, time.perf_counter() - start)
    for line in failures[:20]:
        log.info("FAIL %s", line)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
