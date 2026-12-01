"""Feedback sequence ids (``[action u8][info u16][variant u8]``) and their names from ``datasets.xml``."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

from ..errors import MissingFileError, ReadError

log = logging.getLogger(__name__)

CACHE_VERSION = 1
LEGACY_VALUES: tuple[int, ...] = (1000, 2000, 3000)
NO_SEQUENCE = -1
_TABLE_NAMES: tuple[str, ...] = ("SequenceAction", "SequenceInfo", "SequenceEvent", "FeedbackSequenceType")


@dataclass(frozen=True, slots=True)
class SequenceId:
    """A signed int32 sequence id as stored in ``.fc`` and ``.cfg`` files."""

    value: int

    @property
    def action(self) -> int:
        """Action byte: ``value & 0xFF``."""
        return self.value & 0xFF

    @property
    def info(self) -> int:
        """Info word: ``(value >> 8) & 0xFFFF``."""
        return (self.value >> 8) & 0xFFFF

    @property
    def variant(self) -> int:
        """Variant byte: ``(value >> 24) & 0xFF``."""
        return (self.value >> 24) & 0xFF

    @property
    def is_legacy(self) -> bool:
        """Whether the value is one of the legacy ids (``-1``, ``1000``, ``2000``, ``3000``)."""
        return self.value == NO_SEQUENCE or self.value in LEGACY_VALUES

    @staticmethod
    def compose(action: int, info: int, variant: int) -> SequenceId:
        """Build the signed int32 id from its three parts.

        Raises:
            ValueError: a part is outside its byte or word range.
        """
        if not 0 <= action <= 0xFF or not 0 <= info <= 0xFFFF or not 0 <= variant <= 0xFF:
            raise ValueError(f"sequence parts out of range: action={action} info={info} variant={variant}")
        unsigned = action | (info << 8) | (variant << 24)
        if unsigned >= 2**31:
            unsigned -= 2**32
        return SequenceId(unsigned)


IDLE_INFO = 110  # SequenceInfo "Idle" (datasets.xml)


def closest_sequence(wanted: int, available: Iterable[int]) -> int | None:
    """The sequence a unit plays when asked for ``wanted``: the exact id; else one with the same info and variant;
    else the same info; else an Idle. Among several, the nearest action wins. None when nothing fits.

    (guess) The game's fallback is unknown; feedback asks units for sequences they lack (a cow for Building / Idle
    while the cow has only Combat / Audience Idle), and without a fallback those units froze.
    """
    ids = list(available)
    if wanted in ids:
        return wanted
    if wanted == NO_SEQUENCE or not ids:
        return None
    want = SequenceId(wanted)
    parts = [(i, SequenceId(i)) for i in ids if i != NO_SEQUENCE]
    rules: tuple[Callable[[SequenceId], bool], ...] = (
        lambda s: s.info == want.info and s.variant == want.variant,
        lambda s: s.info == want.info,
        lambda s: s.info == IDLE_INFO,
    )
    for fits in rules:
        found = [(abs(s.action - want.action), i) for i, s in parts if fits(s)]
        if found:
            return min(found)[1]
    return None


class SequenceCatalog:
    """Names of sequence actions, infos, events and feedback sequence types, keyed by their data ids."""

    def __init__(
        self,
        actions: dict[int, str],
        infos: dict[int, str],
        events: dict[int, str],
        feedback_types: dict[int, str],
    ) -> None:
        """Create the catalog from the four ``data id -> name`` tables."""
        self._actions: dict[int, str] = dict(actions)
        self._infos: dict[int, str] = dict(infos)
        self._events: dict[int, str] = dict(events)
        self._feedback_types: dict[int, str] = dict(feedback_types)

    @staticmethod
    def build(datasets_xml: Path) -> SequenceCatalog:
        """Read the four sequence datasets from ``data/base/config/game/datasets.xml``.

        Items use their XML ``Id`` (data id), not the Lua index. Items without a numeric id are logged and skipped.

        Raises:
            MissingFileError: the file does not exist.
            ReadError: the file is not valid XML.
        """
        if not datasets_xml.is_file():
            raise MissingFileError("datasets.xml not found", path=str(datasets_xml))
        try:
            root = ElementTree.parse(datasets_xml).getroot()
        except ElementTree.ParseError as exc:
            raise ReadError(f"datasets.xml is not valid XML: {exc}", path=str(datasets_xml)) from exc
        except OSError as exc:
            raise ReadError(f"cannot read datasets.xml: {exc}", path=str(datasets_xml)) from exc
        tables: dict[str, dict[int, str]] = {name: {} for name in _TABLE_NAMES}
        seen: set[str] = set()
        for dataset in root.iter("DataSet"):
            name = dataset.findtext("Name")
            if name not in tables or name in seen:
                continue
            seen.add(name)
            tables[name] = _read_items(dataset, datasets_xml)
        for name in _TABLE_NAMES:
            if name not in seen:
                log.warning("dataset %s not found in %s", name, datasets_xml)
        log.info(
            "sequence catalog: %d actions, %d infos, %d events",
            len(tables["SequenceAction"]),
            len(tables["SequenceInfo"]),
            len(tables["SequenceEvent"]),
        )
        return SequenceCatalog(
            tables["SequenceAction"],
            tables["SequenceInfo"],
            tables["SequenceEvent"],
            tables["FeedbackSequenceType"],
        )

    @staticmethod
    def load_or_build(datasets_xml: Path, cache_file: Path) -> SequenceCatalog:
        """Load the cached catalog when the source size and mtime still match, otherwise build and cache it."""
        stat_size, stat_mtime = _source_stamp(datasets_xml)
        cached = _read_cache(cache_file, stat_size, stat_mtime)
        if cached is not None:
            return cached
        catalog = SequenceCatalog.build(datasets_xml)
        catalog._save(cache_file, stat_size, stat_mtime)
        return catalog

    def label(self, seq: SequenceId) -> str:
        """Return a readable label such as ``"Building / Cook (15)"``.

        Legacy ids give ``"legacy 1000"``, ``-1`` gives ``"none (-1)"``, unknown ids give ``"unknown 0x…"``.
        """
        if seq.value == NO_SEQUENCE:
            return "none (-1)"
        if seq.value in LEGACY_VALUES:
            return f"legacy {seq.value}"
        action_name = self._actions.get(seq.action)
        info_name = self._infos.get(seq.info)
        if action_name is None and info_name is None:
            return f"unknown 0x{seq.value & 0xFFFFFFFF:08X}"
        action_text = action_name if action_name is not None else f"action 0x{seq.action:02X}"
        info_text = info_name if info_name is not None else f"info 0x{seq.info:04X}"
        return f"{action_text} / {info_text} ({seq.variant})"

    def actions(self) -> list[tuple[int, str]]:
        """Return ``(data id, name)`` of all sequence actions, ordered by id."""
        return sorted(self._actions.items())

    def infos(self) -> list[tuple[int, str]]:
        """Return ``(data id, name)`` of all sequence infos, ordered by id."""
        return sorted(self._infos.items())

    def events(self) -> list[tuple[int, str]]:
        """Return ``(data id, name)`` of all sequence events, ordered by id."""
        return sorted(self._events.items())

    def feedback_types(self) -> list[tuple[int, str]]:
        """Return ``(data id, name)`` of all feedback sequence types, ordered by id."""
        return sorted(self._feedback_types.items())

    def _save(self, cache_file: Path, size: int, mtime_ns: int) -> None:
        """Write the catalog as JSON; a write failure is logged, not raised."""
        payload: dict[str, object] = {
            "version": CACHE_VERSION,
            "size": size,
            "mtime_ns": mtime_ns,
            "actions": [list(item) for item in self.actions()],
            "infos": [list(item) for item in self.infos()],
            "events": [list(item) for item in self.events()],
            "feedback_types": [list(item) for item in self.feedback_types()],
        }
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        except OSError as exc:
            log.warning("could not write sequence catalog cache %s: %s", cache_file, exc)


def _read_items(dataset: ElementTree.Element, source: Path) -> dict[int, str]:
    """Return the ``Id -> Name`` items of one ``DataSet`` element."""
    items: dict[int, str] = {}
    for item in dataset.findall("Items/Item"):
        name = item.findtext("Name")
        id_text = item.findtext("Id")
        if name is None or id_text is None:
            log.warning("dataset item without Name or Id in %s", source)
            continue
        try:
            items[int(id_text.strip())] = name
        except ValueError:
            log.warning("dataset item with non-numeric Id %r in %s", id_text, source)
    return items


def _source_stamp(path: Path) -> tuple[int, int]:
    """Return ``(size, mtime_ns)`` of the source file."""
    try:
        stat = path.stat()
    except FileNotFoundError as exc:
        raise MissingFileError("datasets.xml not found", path=str(path)) from exc
    except OSError as exc:
        raise ReadError(f"cannot stat datasets.xml: {exc}", path=str(path)) from exc
    return stat.st_size, stat.st_mtime_ns


def _read_cache(cache_file: Path, size: int, mtime_ns: int) -> SequenceCatalog | None:
    """Return the cached catalog when it matches the source stamp, otherwise ``None``."""
    try:
        raw = json.loads(cache_file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        log.warning("sequence catalog cache %s unreadable, rebuilding: %s", cache_file, exc)
        return None
    if not isinstance(raw, dict):
        return None
    if raw.get("version") != CACHE_VERSION or raw.get("size") != size or raw.get("mtime_ns") != mtime_ns:
        return None
    try:
        tables = [
            {int(item_id): str(name) for item_id, name in raw[key]}
            for key in ("actions", "infos", "events", "feedback_types")
        ]
    except (KeyError, TypeError, ValueError) as exc:
        log.warning("sequence catalog cache %s is malformed, rebuilding: %s", cache_file, exc)
        return None
    return SequenceCatalog(tables[0], tables[1], tables[2], tables[3])
