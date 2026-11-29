"""Anim rdm writer: round trip against the reader, and key reduction."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest

from anno117_tools.core.geometry.animation_clip import AnimationClip
from anno117_tools.core.geometry.animation_writer import write_rdm_animation
from anno117_tools.core.geometry.key_reducer import drop_redundant_keys
from anno117_tools.core.geometry.rdm_mesh_reader import read_rdm_animations


def _same(a: AnimationClip, b: AnimationClip, tol: float = 1e-5) -> None:
    assert a.name == b.name
    assert abs(a.duration - b.duration) < 1e-3
    assert [t[0] for t in a.tracks] == [t[0] for t in b.tracks]
    for (_, t1, r1, p1), (_, t2, r2, p2) in zip(a.tracks, b.tracks, strict=True):
        assert np.allclose(t1, t2, atol=tol)
        assert np.allclose(r1, r2, atol=tol)
        assert np.allclose(p1, p2, atol=tol)


def _clip() -> AnimationClip:
    t = np.array([0.0, 0.5, 1.0])
    q = np.array([[0.0, 0.0, 0.0, 1.0], [0.1, 0.2, 0.3, 0.9273618], [0.0, 0.0, 0.7071068, 0.7071068]])
    p = np.array([[0.0, 0.0, 0.0], [1.0, 2.0, 3.0], [0.0, 1.0, 0.5]])
    return AnimationClip("clip", 1.0, 15, (("root", t, q, p), ("arm", t[:2], q[:2], p[:2])))


def test_round_trip_synthetic() -> None:
    clip = _clip()
    back = read_rdm_animations(write_rdm_animation(clip))
    assert len(back) == 1
    _same(clip, back[0])


def test_drop_redundant_keys() -> None:
    t = np.linspace(0.0, 1.0, 11)
    pos = np.stack([t * 2.0, np.zeros(11), np.zeros(11)], axis=1)
    rot = np.tile([0.0, 0.0, 0.0, 1.0], (11, 1))
    clip = AnimationClip("c", 1.0, 15, (("j", t, rot, pos),))
    out = drop_redundant_keys(clip)
    assert len(out.tracks[0][1]) == 2
    pos[5, 1] = 1.0
    bent = drop_redundant_keys(AnimationClip("c", 1.0, 15, (("j", t, rot, pos),)))
    assert 5 in [round(x * 10) for x in bent.tracks[0][1]]


@pytest.mark.corpus
def test_round_trip_game_file() -> None:
    game = os.environ.get("ANNO117_GAME_DIR")
    if not game:
        pytest.skip("ANNO117_GAME_DIR unset")
    files = sorted(Path(game).rglob("*.rdm"))
    tested = 0
    for path in files:
        if "anim" not in path.parts[-2].lower() and "anim" not in path.name.lower():
            continue
        clips = read_rdm_animations(path.read_bytes())
        if not clips:
            continue
        back = read_rdm_animations(write_rdm_animation(clips[0]))
        _same(clips[0], back[0])
        tested += 1
        if tested >= 3:
            break
    if tested == 0:
        pytest.skip("no anim rdm found")
