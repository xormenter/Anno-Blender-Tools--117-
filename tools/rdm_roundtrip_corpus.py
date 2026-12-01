"""Round-trip a sample of the game's ``.rdm`` files through the vendored reader and writer (read only on GAME).

Usage::

    python tools/rdm_roundtrip_corpus.py [--game <game folder>] --sample 2000 --seed 2026 \
        [--kinds static,skinned,anim,cloth,plant] [--details 20]

Reports byte-identical, field-equal (``read_rdm(write) == read_rdm(orig)``), different, errors and, for every file
that is not byte-identical, the first differing offset and the R1 difference class (D1-D7) when recognisable.
"""

from __future__ import annotations

import argparse
import logging
import os
import random
import struct
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from anno117_tools.vendor.annotoolbox_formats.rdmread import SRdmFile, read_rdm
from anno117_tools.vendor.annotoolbox_formats.rdmwrite import write_file
from tools.dev_paths import add_game_dir_argument

log = logging.getLogger("rdm_roundtrip_corpus")

KINDS: tuple[str, ...] = ("static", "skinned", "anim", "cloth", "plant")
_CLOTH_WORDS: tuple[str, ...] = ("cloth", "flag", "banner", "sail")
_PLANT_WORDS: tuple[str, ...] = ("vegetation", "plant", "tree", "field")


@dataclass(frozen=True)
class Outcome:
    """The result for one file."""

    path: str
    kind: str
    status: str  # identical | field_equal | different | error
    offset: int | None = None
    diff_class: str = ""
    message: str = ""


def list_rdms(game: Path) -> list[Path]:
    """Every ``.rdm`` below ``game`` (sorted, so a seed picks the same files every run)."""
    out: list[Path] = []
    for root, _dirs, files in os.walk(game):
        out += [Path(root) / name for name in files if name.lower().endswith(".rdm")]
    return sorted(out)


def kind_of(path: Path, rdm: SRdmFile | None) -> str:
    """The stratum of a file: anim, cloth, plant, skinned or static."""
    lowered = path.as_posix().lower()
    if rdm is not None and not rdm.meshes and rdm.animations:
        return "anim"
    if "/anim" in lowered:
        return "anim"
    if any(word in lowered for word in _CLOTH_WORDS):
        return "cloth"
    if any(word in lowered for word in _PLANT_WORDS):
        return "plant"
    if rdm is not None and any(mesh.skeleton is not None for mesh in rdm.meshes):
        return "skinned"
    return "static"


def first_difference(a: bytes, b: bytes) -> int | None:
    """The first offset where ``a`` and ``b`` differ (the shorter length when one is a prefix), None if equal."""
    for at in range(min(len(a), len(b))):
        if a[at] != b[at]:
            return at
    return None if len(a) == len(b) else min(len(a), len(b))


def _u32(data: bytes, at: int) -> int:
    if at < 0 or at + 4 > len(data):
        return 0
    value: int = struct.unpack_from("<I", data, at)[0]
    return value


def classify(orig: bytes, written: bytes) -> str:
    """The R1 difference class (D1-D7) the original shows that the written file does not keep, or ``?``."""
    h1 = 0x1C
    if _u32(orig, h1 - 4) != _u32(written, h1 - 4):
        return "D1"
    export = _u32(orig, h1)
    if _u32(orig, export + 8) and not _u32(written, _u32(written, h1) + 8):
        return "D2"
    if _u32(orig, h1 + 0x1C) and not _u32(written, h1 + 0x1C):
        return "D4"
    mats = _u32(orig, h1 + 8)
    for k in range(_u32(orig, mats - 8) if mats else 0):
        record = _u32(orig, mats + k * _u32(orig, mats - 4))
        if record and _u32(orig, record + 8) != _u32(written, _u32(written, _u32(written, h1 + 8) + k * 0x1C) + 8):
            return "D3"
    if mats:
        return "D5"
    return "?"


def run_one(path: Path) -> Outcome:
    """Read, write and compare one file."""
    data = path.read_bytes()
    rdm: SRdmFile | None = None
    try:
        rdm = read_rdm(data)
        written = write_file(rdm)
        back = read_rdm(written)
    except Exception as error:  # per-file boundary: record and continue
        message = f"{type(error).__name__}: {error}"
        return Outcome(
            str(path), kind_of(path, rdm), "error", diff_class="D7" if "joints" in message else "", message=message
        )
    kind = kind_of(path, rdm)
    if written == data:
        return Outcome(str(path), kind, "identical")
    status = "field_equal" if back == rdm else "different"
    return Outcome(str(path), kind, status, first_difference(data, written), classify(data, written))


def run_sample(files: list[Path], count: int, seed: int, kinds: set[str]) -> list[Outcome]:
    """Up to ``count`` outcomes of files picked by ``seed`` (shuffled), keeping only files of ``kinds``."""
    order = list(files)
    random.Random(seed).shuffle(order)
    out: list[Outcome] = []
    for path in order:
        if len(out) >= count:
            break
        outcome = run_one(path)
        if outcome.kind in kinds:
            out.append(outcome)
    return out


def main(argv: list[str] | None = None) -> int:
    """Command line entry point; returns 0 when every file is byte-identical or field-equal."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_game_dir_argument(parser)
    parser.add_argument("--sample", type=int, default=200)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--kinds", default=",".join(KINDS))
    parser.add_argument("--details", type=int, default=20, help="non-identical files to list")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    kinds = {kind.strip() for kind in args.kinds.split(",") if kind.strip()}
    outcomes = run_sample(list_rdms(args.game), args.sample, args.seed, kinds)
    status = Counter(outcome.status for outcome in outcomes)
    total = len(outcomes) or 1
    log.info("files %d", len(outcomes))
    for name in ("identical", "field_equal", "different", "error"):
        log.info("%-12s %6d  %6.2f%%", name, status[name], 100.0 * status[name] / total)
    log.info("classes %s", dict(Counter(o.diff_class for o in outcomes if o.status != "identical")))
    log.info("kinds %s", dict(Counter((o.kind, o.status) for o in outcomes)))
    for outcome in [o for o in outcomes if o.status != "identical"][: args.details]:
        where = f"{outcome.offset:#x}" if outcome.offset is not None else "-"
        log.info("%s %s %s %s %s", outcome.status, outcome.diff_class, where, outcome.path, outcome.message)
    return 0 if not status["different"] and not status["error"] else 1


if __name__ == "__main__":
    sys.exit(main())
