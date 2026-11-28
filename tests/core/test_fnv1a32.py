from __future__ import annotations

import os
import random
from pathlib import Path

import pytest

from anno117_tools.core.codecs.asset_reader import read_asset
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.domain.element import ElementRef
from anno117_tools.core.errors import AnnoError
from anno117_tools.core.geometry.fnv import fnv1a32
from anno117_tools.core.geometry.rdm_mesh_reader import read_rdm_meshes
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.vfs.directory_source import DirectorySource
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem
from anno117_tools.core.vfs.path_resolver import model_path_candidates


def test_known_vectors() -> None:
    assert fnv1a32(b"") == 0x811C9DC5
    assert fnv1a32(b"a") == 0xE40C292C
    assert fnv1a32(b"foobar") == 0xBF9CF968


def test_matches_vendored_reference() -> None:
    def reference(data: bytes) -> int:
        value = 2166136261
        for byte in data:
            value = ((value ^ byte) * 16777619) % (1 << 32)
        return value

    for text in (b"c_root_loc", b"l_hip_jnt", b"x" * 40):
        assert fnv1a32(text) == reference(text)


@pytest.mark.corpus
def test_corpus_bonehash_matches_rdm_joints() -> None:
    """Opt-in: BoneHash values of up to 50 sampled vanilla cfgs with BONELINK vs the joints of the linked rdm."""
    game = os.environ.get("ANNO117_GAME_DIR")
    if not game:
        pytest.skip("ANNO117_GAME_DIR is not set")
    root = Path(game)
    fs = LayeredFileSystem([DirectorySource(root, "game")])
    registry = SchemaRegistry.load_default()
    files = sorted((root / "data").rglob("*.cfg"))
    sample = random.Random(28).sample(files, min(3000, len(files)))
    cfgs = links = resolvable = matched = 0
    for path in sample:
        if cfgs >= 50:
            break
        if b"BONELINK_TRANSFORM" not in path.read_bytes():
            continue
        rel = DataPath.of(path.relative_to(root).as_posix())
        try:
            main = read_asset(fs, rel, registry).graphics.root.items("Config")[0]
        except AnnoError:
            continue
        cfgs += 1
        models = main.items("Models")
        for key in ("Models", "Files", "Particles", "Lights", "Decals", "Clothes"):
            for part in main.items(key):
                for t in part.items("Transformer"):
                    h, ref = t.value("BoneHash"), t.value("ModelID")
                    if t.spec != "BONELINK_TRANSFORM" or not isinstance(h, int) or not isinstance(ref, ElementRef):
                        continue
                    links += 1
                    target = next((m for m in models if m.uid == ref.target_uid), None)
                    if target is None and ref.unresolved_index is not None and ref.unresolved_index < len(models):
                        target = models[ref.unresolved_index]
                    if target is None:
                        continue
                    name = target.value("FileName")
                    found = next((c for c in model_path_candidates(str(name)) if fs.exists(c)), None)
                    if found is None:
                        continue
                    content = read_rdm_meshes(fs.read(found))
                    hashes = {fnv1a32(j.name.rstrip(b"\0")) for s in content.skeletons for j in s.joints}
                    resolvable += 1
                    matched += h in hashes
    print(f"CORPUS bonelink cfgs={cfgs} links={links} resolvable={resolvable} matched={matched}")
    assert resolvable == 0 or matched / resolvable > 0.9
