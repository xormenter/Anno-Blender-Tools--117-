from __future__ import annotations

import json
from pathlib import Path

import pytest

from anno117_tools.core.errors import MissingFileError, ReadError
from anno117_tools.core.game_data.sequence_catalog import SequenceCatalog, SequenceId
from tools.dev_paths import FIXTURES_DIR

FIXTURES = FIXTURES_DIR / "game_data"
R3_EXAMPLE = 251733507


def test_r3_example_decodes_to_parts() -> None:
    seq = SequenceId(R3_EXAMPLE)
    assert seq.action == 3
    assert seq.info == 294
    assert seq.variant == 15
    assert not seq.is_legacy


def test_compose_round_trips_r3_example() -> None:
    assert SequenceId.compose(3, 294, 15) == SequenceId(R3_EXAMPLE)


def test_compose_produces_negative_value_for_high_variant() -> None:
    seq = SequenceId.compose(1, 0, 255)
    assert seq.value < 0
    assert (seq.action, seq.info, seq.variant) == (1, 0, 255)


@pytest.mark.parametrize(
    ("action", "info", "variant"),
    [(-1, 0, 0), (256, 0, 0), (0, 65536, 0), (0, 0, 256)],
)
def test_compose_rejects_out_of_range_parts(action: int, info: int, variant: int) -> None:
    with pytest.raises(ValueError):
        SequenceId.compose(action, info, variant)


@pytest.mark.parametrize("value", [-1, 1000, 2000, 3000])
def test_legacy_ids_are_flagged(value: int) -> None:
    assert SequenceId(value).is_legacy


def test_negative_value_uses_unsigned_view_for_parts() -> None:
    seq = SequenceId(-1)
    assert (seq.action, seq.info, seq.variant) == (255, 65535, 255)


def test_build_reads_tables_by_data_id() -> None:
    catalog = SequenceCatalog.build(FIXTURES / "datasets_small.xml")
    assert catalog.actions() == [(0, "Legacy"), (3, "Building")]
    assert catalog.infos() == [(291, "LegacyDefault"), (294, "Cook")]
    assert catalog.events() == [(1, "TestEvent")]
    assert catalog.feedback_types() == [(0, "Default"), (1, "Work")]


def test_label_known_sequence() -> None:
    catalog = SequenceCatalog.build(FIXTURES / "datasets_small.xml")
    assert catalog.label(SequenceId(R3_EXAMPLE)) == "Building / Cook (15)"


def test_label_legacy_and_none() -> None:
    catalog = SequenceCatalog.build(FIXTURES / "datasets_small.xml")
    assert catalog.label(SequenceId(1000)) == "legacy 1000"
    assert catalog.label(SequenceId(-1)) == "none (-1)"


def test_label_unknown_parts() -> None:
    catalog = SequenceCatalog.build(FIXTURES / "datasets_small.xml")
    assert catalog.label(SequenceId.compose(77, 9999, 2)) == "unknown 0x02270F4D"
    assert catalog.label(SequenceId.compose(3, 9999, 2)) == "Building / info 0x270F (2)"
    assert catalog.label(SequenceId.compose(77, 294, 0)) == "action 0x4D / Cook (0)"


def test_build_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(MissingFileError):
        SequenceCatalog.build(tmp_path / "datasets.xml")


def test_build_invalid_xml_raises(tmp_path: Path) -> None:
    broken = tmp_path / "datasets.xml"
    broken.write_text("<DataSets>", encoding="utf-8")
    with pytest.raises(ReadError):
        SequenceCatalog.build(broken)


def test_load_or_build_caches_and_reuses(tmp_path: Path) -> None:
    cache = tmp_path / "sequences.json"
    first = SequenceCatalog.load_or_build(FIXTURES / "datasets_small.xml", cache)
    assert cache.is_file()
    second = SequenceCatalog.load_or_build(FIXTURES / "datasets_small.xml", cache)
    assert second.actions() == first.actions()
    assert second.label(SequenceId(R3_EXAMPLE)) == "Building / Cook (15)"
    assert second.feedback_types() == first.feedback_types()


def test_stale_or_malformed_cache_is_rebuilt(tmp_path: Path) -> None:
    source = FIXTURES / "datasets_small.xml"
    cache = tmp_path / "sequences.json"
    cache.write_text(json.dumps({"version": 1, "size": 0, "mtime_ns": 0}), encoding="utf-8")
    assert SequenceCatalog.load_or_build(source, cache).infos() == [(291, "LegacyDefault"), (294, "Cook")]
    stat = source.stat()
    cache.write_text(
        json.dumps({"version": 1, "size": stat.st_size, "mtime_ns": stat.st_mtime_ns, "actions": [["x", "y"]]}),
        encoding="utf-8",
    )
    assert SequenceCatalog.load_or_build(source, cache).actions() == [(0, "Legacy"), (3, "Building")]


def test_closest_sequence_falls_back_by_info_then_idle() -> None:
    from anno117_tools.core.game_data.sequence_catalog import closest_sequence

    idle = [SequenceId.compose(1, 110, 6).value, SequenceId.compose(2, 110, 6).value]
    walk = SequenceId.compose(1, 123, 6).value
    cow = [*idle, walk]
    assert closest_sequence(walk, cow) == walk  # exact
    assert closest_sequence(SequenceId.compose(3, 110, 6).value, cow) == idle[1]  # same info + variant, nearest action
    assert closest_sequence(SequenceId.compose(1, 123, 2).value, cow) == walk  # same info, other variant
    assert closest_sequence(SequenceId.compose(5, 131, 2).value, cow) == idle[1]  # unknown info: an Idle
    assert closest_sequence(SequenceId.compose(1, 131, 2).value, [walk]) is None  # nothing fits
    assert closest_sequence(-1, cow) is None
