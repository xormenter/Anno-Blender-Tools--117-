from __future__ import annotations

import random

from anno117_tools.core.game_data.asset_record import AssetRecord
from anno117_tools.core.game_data.unit_resolver import UnitResolver

_RECORDS = {
    1: AssetRecord(1, variations=("a.cfg", "a.cfg", "b.cfg")),
    2: AssetRecord(2, variations=None),
}


def _resolver() -> UnitResolver:
    return UnitResolver(_RECORDS.get)


def test_unit_cfgs_keeps_duplicates_and_unknown_is_empty() -> None:
    assert _resolver().unit_cfgs(1) == ("a.cfg", "a.cfg", "b.cfg")
    assert _resolver().unit_cfgs(2) == ()
    assert _resolver().unit_cfgs(99) == ()


def test_pick_is_seeded_and_weighted() -> None:
    r = _resolver()
    assert r.pick([(1, 0)], random.Random(5)) == r.pick([(1, 0)], random.Random(5))
    rng = random.Random(1)
    picks = [r.pick([(1, 0)], rng)[1] for _ in range(300)]
    assert picks.count("a.cfg") > picks.count("b.cfg")
    assert set(picks) == {"a.cfg", "b.cfg"}


def test_pick_without_variations_or_pairs() -> None:
    r = _resolver()
    assert r.pick([(2, 0)], random.Random(0)) == (2, "")
    assert r.pick([], random.Random(0)) == (0, "")
