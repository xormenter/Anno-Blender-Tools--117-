"""Golden comparison and timing for the vendored rdm reader (PERF1).

    python -m tools.bench.rdmread_golden capture --out SNAPSHOT.pkl   # with the reference reader
    python -m tools.bench.rdmread_golden compare --out SNAPSHOT.pkl   # after a change: must print 0 differences
    python -m tools.bench.rdmread_golden bench                        # median-of-3 timing, anim vs mesh

The sample is seeded and stratified by kind (``KINDS`` of ``tools/rdm_roundtrip_corpus.py``), plus a few
truncated and garbage byte strings. Each result is dumped deeply (class names, field names, value types,
floats as ``float.hex``) so the comparison catches type changes as well as value changes.
"""

from __future__ import annotations

import argparse
import dataclasses
import os
import pickle
import random
import statistics
import sys
import time
from pathlib import Path

from anno117_tools.vendor.annotoolbox_formats.rdmread import CRdmReadError, read_rdm
from tools.rdm_roundtrip_corpus import KINDS, kind_of, list_rdms

PER_KIND = 200
SEED = 117


def dump(value: object) -> object:
    """A plain, comparable picture of ``value`` with every type name kept."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        fields = tuple((f.name, dump(getattr(value, f.name))) for f in dataclasses.fields(value))
        return (type(value).__module__ + "." + type(value).__qualname__, fields)
    if type(value) is float:
        return ("float", value.hex())
    if isinstance(value, (list, tuple)):
        return (type(value).__name__, tuple(dump(item) for item in value))
    if type(value) in (int, bool, str, bytes, type(None)):
        return (type(value).__name__, value)
    return ("OTHER:" + type(value).__module__ + "." + type(value).__qualname__, repr(value))


def run(data: bytes) -> object:
    try:
        return ("ok", dump(read_rdm(data)))
    except CRdmReadError as error:
        return ("error", type(error).__name__, str(error))


def sample(game: Path) -> list[tuple[str, Path]]:
    by_kind: dict[str, list[Path]] = {kind: [] for kind in KINDS}
    for path in list_rdms(game):
        by_kind[kind_of(path, None)].append(path)
    rng = random.Random(SEED)
    out = []
    for kind in KINDS:
        files = by_kind[kind]
        out += [(kind, path) for path in sorted(rng.sample(files, min(PER_KIND, len(files))))]
    return out


def garbage(files: list[tuple[str, Path]]) -> list[tuple[str, bytes]]:
    rng = random.Random(SEED)
    out = [("empty", b""), ("magic", b"RDM\x01"), ("junk", bytes(rng.randrange(256) for _ in range(512)))]
    for kind, path in files[:: max(1, len(files) // 12)]:
        data = path.read_bytes()
        for frac in (0.1, 0.5, 0.9, 0.99):
            out.append((f"trunc{frac}:{kind}:{path.name}", data[: int(len(data) * frac)]))
        flipped = bytearray(data)
        for _ in range(20):
            flipped[rng.randrange(len(flipped))] = rng.randrange(256)
        out.append((f"flip:{kind}:{path.name}", bytes(flipped)))
    return out


def inputs(game: Path) -> list[tuple[str, str, bytes]]:
    files = sample(game)
    out = [(kind, str(path.relative_to(game)), path.read_bytes()) for kind, path in files]
    out += [("bad", name, data) for name, data in garbage(files)]
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("capture", "compare", "bench"))
    parser.add_argument("--out", type=Path)
    parser.add_argument("--game", type=Path, default=Path(os.environ.get("ANNO117_GAME_DIR", "")))
    args = parser.parse_args(argv)
    items = inputs(args.game)
    if args.mode == "bench":
        groups = {
            "anim": [d for k, _, d in items if k == "anim"],
            "mesh": [d for k, _, d in items if k not in ("anim", "bad")],
        }
        for name, datas in groups.items():
            times = []
            for _ in range(3):
                start = time.perf_counter()
                for data in datas:
                    read_rdm(data)
                times.append(time.perf_counter() - start)
            print(f"{name}: {len(datas)} files, median {statistics.median(times):.3f} s", [round(t, 3) for t in times])
        return 0
    snapshot = {name: run(data) for _, name, data in items}
    if args.mode == "capture":
        args.out.write_bytes(pickle.dumps(snapshot))
        errors = sum(1 for v in snapshot.values() if v[0] == "error")
        print(f"captured {len(snapshot)} inputs ({errors} CRdmReadError)")
        return 0
    golden = pickle.loads(args.out.read_bytes())
    diffs = [name for name in golden.keys() | snapshot.keys() if golden.get(name) != snapshot.get(name)]
    for name in sorted(diffs)[:20]:
        print("DIFF", name)
    print(f"compared {len(golden)} inputs: {len(diffs)} differences")
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main())
