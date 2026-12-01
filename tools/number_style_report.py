"""Corpus check: which float text style (SHORTEST / FIXED6) do game files use?

Usage: python tools/number_style_report.py [--game <game folder>] --sample 2000
Requires tagtree.tag_reader.read_tree (T01).
"""

from __future__ import annotations

import argparse
import logging
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for tools.dev_paths
from anno117_tools.core.domain.asset_document import FloatStyle
from anno117_tools.core.tagtree.number_formatter import float_text_matches, parse_float
from anno117_tools.core.tagtree.tag_node import TagNode
from anno117_tools.core.tagtree.tag_reader import read_tree
from tools.dev_paths import add_game_dir_argument

log = logging.getLogger("number_style_report")
EXTENSIONS = {".cfg", ".ifo", ".fc"}


def classify(root: TagNode) -> str | None:
    """Return 'both', 'shortest', 'fixed6', 'neither' or None when the file has no float leaves."""
    shortest = fixed = True
    seen = False
    for node in root.iter():
        text = node.text
        if not text or ("." not in text and "e" not in text.lower()) or parse_float(text) is None:
            continue
        seen = True
        shortest &= float_text_matches(text, FloatStyle.SHORTEST)
        fixed &= float_text_matches(text, FloatStyle.FIXED6)
    if not seen:
        return None
    if shortest and fixed:
        return "both"
    return "shortest" if shortest else "fixed6" if fixed else "neither"


def main() -> None:
    parser = argparse.ArgumentParser()
    add_game_dir_argument(parser)
    parser.add_argument("--sample", type=int, default=2000)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    files = [p for p in args.game.rglob("*") if p.suffix.lower() in EXTENSIONS]
    random.Random(1).shuffle(files)
    counts: dict[str, int] = {}
    errors = 0
    for path in files[: args.sample]:
        try:
            kind = classify(read_tree(path.read_bytes()))
        except Exception:
            log.exception("failed: %s", path)
            errors += 1
            continue
        if kind:
            counts[kind] = counts.get(kind, 0) + 1
    total = sum(counts.values()) or 1
    for key in ("both", "shortest", "fixed6", "neither"):
        log.info("%-9s %6d  %.2f%%", key, counts.get(key, 0), 100 * counts.get(key, 0) / total)
    log.info("files with floats: %d, read errors: %d", total, errors)


if __name__ == "__main__":
    main()
