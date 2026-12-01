"""Corpus check at the core level: DocumentCodec.write(read(b)) vs b over game cfg/ifo/fc files.

Usage (repo root, PYTHONPATH=.):
  python tools/roundtrip_corpus.py --game <dir> --types cfg,ifo,fc --sample N --seed S \
      --fixed-list tools/corpus_fixed.txt --report out.md --core-only

Sampling is stratified by top folder (data/base, data/dlc01, ..., shared) and seeded. Single process on purpose.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for tools.dev_paths
from anno117_tools.core.codecs.document_codec import DocumentCodec
from anno117_tools.core.domain.asset_document import FileType
from anno117_tools.core.domain.element import Element
from anno117_tools.core.errors import SchemaError
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.tagtree.tree_compare import CompareLevel, compare_bytes
from tools.dev_paths import add_game_dir_argument, blender_exe

log = logging.getLogger("roundtrip_corpus")

FILE_TYPES: dict[str, FileType] = {"cfg": FileType.CFG, "ifo": FileType.IFO, "fc": FileType.FC}
_INDEX = re.compile(r"\[\d+\]")
_TAG = re.compile(rb"<([^<>/]*)>")


@dataclass
class FileResult:
    path: str
    level: str  # IDENTICAL / EQUIVALENT / DIFFERENT / ERROR / SKIPPED
    seconds: float
    stats: dict[str, int] = field(default_factory=dict)
    differences: list[str] = field(default_factory=list)
    error: str = ""
    raw_tags: Counter[str] = field(default_factory=Counter)  # "<owner spec>:<first tag of the fragment>"


def raw_tags(element: Element) -> Counter[str]:
    """Count raw fragments of the tree by owner spec and first tag."""
    found: Counter[str] = Counter()
    stack = [element]
    while stack:
        current = stack.pop()
        for fragment in current.raw:
            tag = _TAG.search(fragment.data)
            found[f"{current.spec}:{tag.group(1).decode('latin-1') if tag else '?'}"] += 1
        for child_list in current.lists:
            stack.extend(child_list.items)
    return found


def stratum(rel: str) -> str:
    """Top folder of a data path: 'data/<second>' below data, else the first segment."""
    parts = rel.split("/")
    if parts[0].lower() == "data" and len(parts) > 2:
        return f"data/{parts[1].lower()}"
    return parts[0].lower()


def collect(game: Path, exts: set[str]) -> dict[str, list[str]]:
    """All data paths (relative, '/') per extension, sorted for reproducible sampling."""
    found: dict[str, list[str]] = {ext: [] for ext in exts}
    for folder, _dirs, names in os.walk(game):
        for name in names:
            ext = name.rsplit(".", 1)[-1].lower()
            if ext in found:
                found[ext].append((Path(folder) / name).relative_to(game).as_posix())
    for paths in found.values():
        paths.sort()
    return found


def stratified_sample(paths: list[str], size: int, rng: random.Random) -> list[str]:
    """Proportional sample per stratum (at least one file per stratum); all files when size <= 0."""
    if size <= 0 or size >= len(paths):
        return list(paths)
    groups: dict[str, list[str]] = defaultdict(list)
    for path in paths:
        groups[stratum(path)].append(path)
    picked: list[str] = []
    for key in sorted(groups):
        members = groups[key]
        share = max(1, round(size * len(members) / len(paths)))
        picked.extend(rng.sample(members, min(share, len(members))))
    return sorted(picked)


def check(codec: DocumentCodec, game: Path, rel: str, file_type: FileType) -> FileResult:
    """Round-trip one file; never raises."""
    start = time.perf_counter()
    stats: dict[str, int] = {}
    try:
        data = (game / rel).read_bytes()
        doc = codec.read(data, file_type, stats)
        out = codec.write(doc)
        result = compare_bytes(data, out)
    except SchemaError as exc:
        return FileResult(rel, "SKIPPED", time.perf_counter() - start, stats, error=str(exc))
    except Exception as exc:  # report and continue with the next file
        log.debug("round trip of %s failed", rel, exc_info=True)
        return FileResult(rel, "ERROR", time.perf_counter() - start, stats, error=f"{type(exc).__name__}: {exc}")
    diffs = [f"{d.path}: {d.message}" for d in result.differences if d.level >= CompareLevel.EQUIVALENT]
    return FileResult(rel, result.level.name, time.perf_counter() - start, stats, diffs, raw_tags=raw_tags(doc.root))


def read_fixed(path: Path | None) -> list[str]:
    """Data paths of the fixed list (one per line, '#' starts a comment)."""
    if path is None or not path.exists():
        return []
    lines = (line.split("#", 1)[0].strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [line.replace("\\", "/") for line in lines if line]


def render_report(results: dict[str, list[FileResult]], args: argparse.Namespace) -> str:
    """Markdown report: totals per type, raw stats, grouped differences, slowest and rawest files."""
    out = ["# Core round-trip corpus report", ""]
    out.append(f"game `{args.game}`, sample {args.sample}/type, seed {args.seed}, mode {MODE[args.blender]}")
    out.append("")
    out.append("| type | files | IDENTICAL | EQUIVALENT | DIFFERENT | ERROR | SKIPPED | total s | max s |")
    out.append("|---|---|---|---|---|---|---|---|---|")
    for ext, rows in results.items():
        levels = Counter(row.level for row in rows)
        total = sum(row.seconds for row in rows)
        peak = max((row.seconds for row in rows), default=0.0)
        cells = [levels.get(k, 0) for k in ("IDENTICAL", "EQUIVALENT", "DIFFERENT", "ERROR", "SKIPPED")]
        out.append(f"| {ext} | {len(rows)} | " + " | ".join(map(str, cells)) + f" | {total:.1f} | {peak:.2f} |")
    for ext, rows in results.items():
        out += ["", f"## {ext}", ""]
        sums: Counter[str] = Counter()
        files_with: Counter[str] = Counter()
        for row in rows:
            sums.update(row.stats)
            files_with.update(key for key, value in row.stats.items() if value)
        out.append(
            "codec counters (sum / files with >0): "
            + (", ".join(f"{key} {sums[key]} / {files_with[key]}" for key in sorted(sums)) or "none")
        )
        tags: Counter[str] = Counter()
        for row in rows:
            tags.update(row.raw_tags)
        if tags:
            out += ["", "raw fragments by owner spec and tag (top 25):", ""]
            out += [f"- `{key}`: {count}" for key, count in tags.most_common(25)]
        groups: Counter[str] = Counter()
        for row in rows:
            for diff in set(_INDEX.sub("[]", item) for item in row.differences):
                groups[diff] += 1
        if groups:
            out += ["", "differences (path, files):", ""]
            out += [f"- `{key}`: {count}" for key, count in groups.most_common(30)]
        bad = [row for row in rows if row.level in ("DIFFERENT", "ERROR", "EQUIVALENT")]
        if bad:
            out += ["", "non-identical files:", ""]
            out += [f"- {row.level} `{row.path}` {row.error or '; '.join(row.differences[:3])}" for row in bad[:40]]
        skipped = [row for row in rows if row.level == "SKIPPED"]
        if skipped:
            out += ["", f"skipped: {len(skipped)} ({skipped[0].error})"]
        rawest = sorted(rows, key=lambda row: -row.stats.get("raw_fragments", 0) - row.stats.get("raw_whole_nodes", 0))
        rawest = [row for row in rawest[:10] if row.stats.get("raw_fragments", 0) + row.stats.get("raw_whole_nodes", 0)]
        if rawest:
            out += ["", "most raw (fragments + whole nodes):", ""]
            out += [
                f"- `{row.path}`: {row.stats.get('raw_fragments', 0)} + {row.stats.get('raw_whole_nodes', 0)}"
                for row in rawest
            ]
        slow = sorted(rows, key=lambda row: -row.seconds)[:5]
        out += ["", "slowest: " + ", ".join(f"`{row.path}` {row.seconds:.2f}s" for row in slow)]
    return "\n".join(out) + "\n"


MODE = {True: "blender", False: "core-only"}
WORKER = Path(__file__).with_name("blender_roundtrip_worker.py")


def run_blender(args: argparse.Namespace, cfgs: list[str]) -> dict[str, list[FileResult]]:
    """Run the worker per batch of cfgs; rows are grouped by file kind (cfg / ifo / fc / forced)."""
    results: dict[str, list[FileResult]] = defaultdict(list)
    forced_left = args.force_rdm
    with tempfile.TemporaryDirectory(prefix="anno_corpus_") as tmp:
        for number in range(0, len(cfgs), args.batch_size):
            batch = cfgs[number : number + args.batch_size]
            listing, out = Path(tmp) / f"b{number}.txt", Path(tmp) / f"b{number}.json"
            listing.write_text(chr(10).join(batch), encoding="utf-8")
            cmd = [str(args.blender_exe), "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(WORKER), "--"]
            cmd += [
                "--list",
                str(listing),
                "--out",
                str(out),
                "--game",
                str(args.game),
                "--force-rdm",
                str(forced_left),
            ]
            done = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if not out.is_file():
                tail = (done.stdout + done.stderr)[-300:].replace(chr(10), " ")
                for rel in batch:
                    results["cfg"].append(
                        FileResult(rel, "ERROR", 0.0, error=f"worker crashed (exit {done.returncode}): {tail}")
                    )
                continue
            for row in json.loads(out.read_text(encoding="utf-8")):
                if row["kind"] == "forced" and row["level"] != "SKIPPED":
                    forced_left -= 1
                results[row["kind"]].append(
                    FileResult(
                        row["path"], row["level"], row["seconds"], differences=row["differences"], error=row["error"]
                    )
                )
                if row.get("rdm_written"):
                    results["rdm-written"].append(
                        FileResult(
                            row["path"],
                            "DIFFERENT",
                            0.0,
                            error=f"{row['rdm_written']} rdm written for unchanged meshes",
                        )
                    )
            log.info("batch %d..%d done", number, number + len(batch))
    return dict(results)


def main(argv: list[str] | None = None) -> int:
    """Entry point; returns 0 when every checked file is IDENTICAL or EQUIVALENT (skipped files are ignored)."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_game_dir_argument(parser)
    parser.add_argument("--types", default="cfg,ifo,fc")
    parser.add_argument("--sample", type=int, default=200, help="files per type, 0 = all")
    parser.add_argument("--seed", type=int, default=117)
    parser.add_argument("--fixed-list", type=Path, default=None)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--core-only", action="store_true", help="core codec only (default)")
    parser.add_argument("--blender", action="store_true", help="import + export through headless Blender")
    parser.add_argument("--batch-size", type=int, default=25, help="cfgs per Blender process")
    parser.add_argument("--force-rdm", type=int, default=0, help="Blender mode: forced rdm re-exports")
    parser.add_argument("--blender-exe", type=Path, default=blender_exe(), help="default: configured or detected")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("anno117_tools").setLevel(logging.ERROR)
    exts = {ext.strip().lower() for ext in args.types.split(",") if ext.strip()}
    codec = DocumentCodec(SchemaRegistry.load_default())
    rng = random.Random(args.seed)
    found = collect(args.game, exts)
    fixed = read_fixed(args.fixed_list)
    results: dict[str, list[FileResult]] = {}
    failed = False
    if args.blender:
        cfgs: dict[str, None] = {}
        for ext in sorted(exts):
            picked = stratified_sample(found[ext], args.sample, rng)
            extra = [p for p in fixed if p.lower().endswith("." + ext) and (args.game / p).exists()]
            for rel in extra + picked:
                owner = rel.rsplit(".", 1)[0] + ".cfg"
                if (args.game / owner).is_file():
                    cfgs[owner] = None
        results = run_blender(args, list(cfgs))
        for ext, rows in results.items():
            levels = Counter(row.level for row in rows)
            failed = failed or bool(levels.get("DIFFERENT") or levels.get("ERROR"))
            log.info("%s: %d files %s", ext, len(rows), dict(levels))
        report = render_report(results, args)
        if args.report is not None:
            args.report.write_text(report, encoding="utf-8")
        else:
            sys.stdout.write(report)
        return 1 if failed else 0
    for ext in sorted(exts):
        picked = stratified_sample(found[ext], args.sample, rng)
        extra = [p for p in fixed if p.lower().endswith("." + ext) and p not in picked and (args.game / p).exists()]
        rows = [check(codec, args.game, rel, FILE_TYPES[ext]) for rel in extra + picked]
        results[ext] = rows
        levels = Counter(row.level for row in rows)
        failed = failed or bool(levels.get("DIFFERENT") or levels.get("ERROR"))
        log.info("%s: %d files %s", ext, len(rows), dict(levels))
    report = render_report(results, args)
    if args.report is not None:
        args.report.write_text(report, encoding="utf-8")
    else:
        sys.stdout.write(report)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
