"""CLI: python -m tools.schema_gen cfg|ifo|fc --game DIR --out FILE [--sample N] [--workers N] [--report FILE]."""

from __future__ import annotations

import argparse
import json
import logging
import multiprocessing
import random
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from anno117_tools.core.tagtree.tag_reader import read_tree

from .cfg_classifier import CfgClassifier
from .classifier import Classifier
from .emit import dumps_schema, emit_schema
from .fc_classifier import FcClassifier
from .ifo_classifier import IfoClassifier
from .scanner import StatsTable, merge_tables, scan_tree

log = logging.getLogger("tools.schema_gen")

_CLASSIFIERS: dict[str, tuple[str, Callable[[], Classifier]]] = {
    "cfg": ("cfg", CfgClassifier),
    "ifo": ("ifo", IfoClassifier),
    "fc": ("fc", FcClassifier),
}
MAX_BYTES = 8_000_000  # larger files (the 107 MB volcano ifo) are skipped by the scan


def collect(game: Path, ext: str) -> list[Path]:
    """All files with the extension below game/data and game/shared, sorted."""
    files: list[Path] = []
    for sub in ("data", "shared"):
        folder = game / sub
        if folder.is_dir():
            files.extend(folder.rglob(f"*.{ext}"))
    return sorted(files)


def scan_chunk(args: tuple[str, Sequence[str]]) -> tuple[StatsTable, list[str]]:
    """Scan a chunk of files (worker entry point); returns merged stats and failed file messages."""
    kind, paths = args
    classifier: Classifier = _CLASSIFIERS[kind][1]()
    table: StatsTable = {}
    failed: list[str] = []
    for path in paths:
        try:
            data = Path(path).read_bytes()
            if len(data) > MAX_BYTES:
                failed.append(f"{path}: skipped, {len(data)} bytes")
                continue
            tree = read_tree(data)
            if kind == "ifo":  # the scanned element is <Info>, not the nameless root
                info = tree.find("Info")
                tree = tree if info is None else info
            scan_tree(tree, classifier, table)
        except Exception as exc:  # one bad file must not stop the scan
            log.exception("schema_gen: scanning %s failed", path)
            failed.append(f"{path}: {type(exc).__name__}: {exc}")
    return table, failed


def run(kind: str, files: Sequence[Path], workers: int, chunk: int = 200) -> tuple[StatsTable, list[str]]:
    """Scan files in parallel and merge the statistics in a deterministic order."""
    chunks = [(kind, [str(p) for p in files[i : i + chunk]]) for i in range(0, len(files), chunk)]
    results: list[tuple[StatsTable, list[str]]] = []
    if workers <= 1:
        for index, item in enumerate(chunks):
            results.append(scan_chunk(item))
            log.info("chunk %d/%d", index + 1, len(chunks))
    else:
        with multiprocessing.Pool(workers) as pool:
            for index, result in enumerate(pool.imap(scan_chunk, chunks)):
                results.append(result)
                if (index + 1) % 10 == 0 or index + 1 == len(chunks):
                    log.info("scanned %d/%d files", min((index + 1) * chunk, len(files)), len(files))
    table: StatsTable = {}
    failed: list[str] = []
    for part, errors in results:
        merge_tables(table, part)
        failed.extend(errors)
    return table, failed


def main(argv: list[str] | None = None) -> int:
    """Command line entry point."""
    parser = argparse.ArgumentParser(prog="python -m tools.schema_gen")
    parser.add_argument("kind", choices=sorted(_CLASSIFIERS))
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sample", type=int, default=0, help="scan only N random files (seed 0)")
    parser.add_argument(
        "--workers", type=int, default=1, help="processes (Pool hangs in some Windows shells; 1 = serial)"
    )
    parser.add_argument("--report", type=Path, default=None, help="write the generator report as JSON")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)
    started = time.monotonic()
    ext, cls = _CLASSIFIERS[args.kind]
    files = collect(args.game, ext)
    if args.sample and args.sample < len(files):
        files = sorted(random.Random(0).sample(files, args.sample))
    log.info("scanning %d .%s files with %d workers", len(files), ext, args.workers)
    table, failed = run(args.kind, files, args.workers)
    document, report = emit_schema(table, cls())
    args.out.write_text(dumps_schema(document), encoding="utf-8", newline="\n")
    elapsed = time.monotonic() - started
    report["files"] = len(files)
    report["failed"] = failed
    report["seconds"] = round(elapsed, 1)
    report["occurrences"] = {name: table[name].occurrences for name in document["elements"] if name in table}
    log.info(
        "wrote %s: %d elements, %d failed files, %.1f s", args.out, len(document["elements"]), len(failed), elapsed
    )
    if args.report is not None:
        args.report.write_text(json.dumps(report, indent=1, sort_keys=True), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
