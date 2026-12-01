"""GUID to asset record index built from the game's ``assets.xml``.

The file is about 46 MB, so it is streamed with ``iterparse`` and every ``Asset`` is cleared after it is read.
The result is cached as JSON next to the caller's cache file, keyed by a BLAKE2b digest of the source
(size and mtime are only a fast path).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Collection, Mapping
from pathlib import Path
from xml.etree import ElementTree

from ..errors import MissingFileError, ReadError
from .asset_record import AssetRecord
from .content_hash import file_digest

log = logging.getLogger(__name__)

CACHE_VERSION = 2
_MAX_CHAIN_DEPTH = 32


class AssetIndex:
    """Read-only lookup of asset GUIDs to their records (name, template, base asset, variations, turn speeds)."""

    def __init__(self, records: Mapping[int, AssetRecord]) -> None:
        """Create the index from ``guid -> AssetRecord``."""
        self._records: dict[int, AssetRecord] = dict(records)
        self._keys: tuple[int, ...] = tuple(sorted(self._records))
        self._resolved: dict[int, AssetRecord | None] = {}
        self._cycle_logged = False

    def guids(self) -> frozenset[int]:
        """All GUIDs of the index."""
        return frozenset(self._keys)

    @staticmethod
    def build(assets_xml: Path) -> AssetIndex:
        """Stream ``assets.xml`` and index every asset that has a numeric GUID.

        Assets without a GUID are skipped, a GUID that is not a number is logged and skipped,
        and the first asset wins when a GUID appears twice.

        Raises:
            MissingFileError: the file does not exist.
            ReadError: the file cannot be read or is not valid XML.
        """
        if not assets_xml.is_file():
            raise MissingFileError("assets.xml not found", path=str(assets_xml))
        records: dict[int, AssetRecord] = {}
        try:
            for _event, elem in ElementTree.iterparse(assets_xml, events=("end",)):
                if elem.tag == "Asset":
                    _collect(elem, records, assets_xml)
                    elem.clear()
        except ElementTree.ParseError as exc:
            raise ReadError(f"assets.xml is not valid XML: {exc}", path=str(assets_xml)) from exc
        except OSError as exc:
            raise ReadError(f"cannot read assets.xml: {exc}", path=str(assets_xml)) from exc
        log.info("asset index: %d GUIDs from %s", len(records), assets_xml)
        return AssetIndex(records)

    @staticmethod
    def load_or_build(assets_xml: Path, cache_file: Path, force: bool = False) -> AssetIndex:
        """Load the cached index when the source content is unchanged, otherwise build and cache it.

        Matching size and mtime trust the cached digest. Otherwise (or with ``force``) the source is hashed and
        the cache is used when the digest still matches, then rewritten with the new stamp.
        A missing or unreadable cache is rebuilt. A cache that cannot be written is logged and ignored.

        Raises:
            MissingFileError: ``assets_xml`` does not exist.
            ReadError: ``assets_xml`` cannot be parsed.
        """
        stamp = _source_stamp(assets_xml)
        raw = _read_cache(cache_file)
        if raw is not None and not force and raw.get("size") == stamp[0] and raw.get("mtime_ns") == stamp[1]:
            records = _decode_records(raw, cache_file)
            if records is not None:
                log.info("asset index: loaded %d GUIDs from cache", len(records))
                return AssetIndex(records)
        try:
            digest = file_digest(assets_xml)
        except OSError as exc:
            raise ReadError(f"cannot read assets.xml: {exc}", path=str(assets_xml)) from exc
        if raw is not None and raw.get("hash") == digest:
            records = _decode_records(raw, cache_file)
            if records is not None:
                log.info("asset index: %d GUIDs from cache (content unchanged)", len(records))
                index = AssetIndex(records)
                index._save(cache_file, stamp, digest)
                return index
        index = AssetIndex.build(assets_xml)
        index._save(cache_file, stamp, digest)
        return index

    def record(self, guid: int) -> AssetRecord | None:
        """Return the raw (unresolved) record of ``guid`` or ``None`` when unknown."""
        return self._records.get(guid)

    def resolve(self, guid: int, overlay: Mapping[int, AssetRecord] | None = None) -> AssetRecord | None:
        """Return ``guid`` with unset fields inherited along its ``base_guid`` chain.

        ``overlay`` records win over vanilla ones, for the asset and for every base. The chain is cut at a
        cycle or after 32 steps (logged once). Results are memoised only when ``overlay`` is ``None``.
        """
        if overlay is None and guid in self._resolved:
            return self._resolved[guid]
        result = self._resolve(guid, overlay)
        if overlay is None:
            self._resolved[guid] = result
        return result

    def _resolve(self, guid: int, overlay: Mapping[int, AssetRecord] | None) -> AssetRecord | None:
        """Walk the base chain of ``guid`` and fold it into one record."""
        current = self._lookup(guid, overlay)
        if current is None:
            return None
        result = current
        seen = {guid}
        while current.base_guid is not None:
            base_guid = current.base_guid
            if base_guid in seen or len(seen) >= _MAX_CHAIN_DEPTH:
                if not self._cycle_logged:
                    self._cycle_logged = True
                    log.warning(
                        "asset %d: base chain loops or is deeper than %d, cut at %d",
                        guid,
                        _MAX_CHAIN_DEPTH,
                        base_guid,
                    )
                break
            base = self._lookup(base_guid, overlay)
            if base is None:
                break
            seen.add(base_guid)
            result = result.inherit(base)
            current = base
        return result

    def _lookup(self, guid: int, overlay: Mapping[int, AssetRecord] | None) -> AssetRecord | None:
        """Overlay-first record lookup."""
        if overlay is not None:
            found = overlay.get(guid)
            if found is not None:
                return found
        return self._records.get(guid)

    def name(self, guid: int) -> str | None:
        """Return the editor name of ``guid`` or ``None`` when unknown."""
        rec = self._records.get(guid)
        return None if rec is None else rec.name

    def template(self, guid: int) -> str | None:
        """Return the template name of ``guid`` or ``None`` when unknown."""
        rec = self._records.get(guid)
        return None if rec is None else rec.template

    def search(
        self,
        text: str,
        limit: int = 50,
        template_filter: str | None = None,
        with_variations: bool = False,
        templates: Collection[str] | None = None,
    ) -> list[tuple[int, str, str]]:
        """Find assets whose name contains ``text`` (case-insensitive), ordered by GUID.

        An empty ``text`` matches every asset. ``template_filter`` keeps only assets with exactly that template.
        ``with_variations`` keeps only assets whose resolved variations are non-empty.
        ``templates`` keeps only assets whose resolved (possibly inherited) template is one of them.
        Returns at most ``limit`` tuples of ``(guid, name, template)``.
        """
        if limit <= 0:
            return []
        needle = text.casefold()
        found: list[tuple[int, str, str]] = []
        for guid in self._keys:
            rec = self._records[guid]
            if template_filter is not None and rec.template != template_filter:
                continue
            if needle and needle not in rec.name.casefold():
                continue
            if with_variations or templates is not None:
                resolved = self.resolve(guid)
                if resolved is None or (with_variations and not resolved.variations):
                    continue
                if templates is not None and resolved.template not in templates:
                    continue
            found.append((guid, rec.name, rec.template))
            if len(found) >= limit:
                break
        return found

    def __contains__(self, guid: object) -> bool:
        """Return whether ``guid`` is indexed."""
        return guid in self._records

    def __len__(self) -> int:
        """Return the number of indexed GUIDs."""
        return len(self._records)

    def _save(self, cache_file: Path, stamp: tuple[int, int], digest: str) -> None:
        """Write the index as JSON; a write failure is logged, not raised."""
        payload: dict[str, object] = {
            "version": CACHE_VERSION,
            "size": stamp[0],
            "mtime_ns": stamp[1],
            "hash": digest,
            "records": [
                [
                    r.guid,
                    r.name,
                    r.template,
                    r.base_guid,
                    None if r.variations is None else list(r.variations),
                    r.rotation_speed,
                    r.spot_turn_speed,
                ]
                for r in (self._records[g] for g in self._keys)
            ],
        }
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        except OSError as exc:
            log.warning("could not write asset index cache %s: %s", cache_file, exc)


def _float_text(parent: ElementTree.Element | None, tag: str, guid: int) -> float | None:
    """Read a float child text; ``None`` when absent or not a number."""
    if parent is None:
        return None
    text = parent.findtext(tag)
    if text is None:
        return None
    try:
        return float(text.strip())
    except ValueError:
        log.warning("asset %d: %s %r is not a number", guid, tag, text)
        return None


def _int_text(text: str | None) -> int | None:
    """Parse an optional integer text."""
    if text is None:
        return None
    try:
        return int(text.strip())
    except ValueError:
        return None


def _collect(elem: ElementTree.Element, records: dict[int, AssetRecord], source: Path) -> None:
    """Add one ``Asset`` element to ``records`` when it has a GUID."""
    standard = elem.find("Values/Standard")
    if standard is None:
        return
    guid_text = standard.findtext("GUID")
    if guid_text is None:
        return
    try:
        guid = int(guid_text.strip())
    except ValueError:
        log.warning("asset with non-numeric GUID %r in %s", guid_text, source)
        return
    if guid in records:
        log.debug("duplicate GUID %d in %s, keeping the first", guid, source)
        return
    base_guid = _int_text(elem.findtext("BaseAssetGUID"))
    if base_guid is None:
        base_guid = _int_text(standard.findtext("BaseAssetGUID"))
    variations_elem = elem.find("Values/Object/Variations")
    variations: tuple[str, ...] | None = None
    if variations_elem is not None:
        variations = tuple((f.text or "").strip() for f in variations_elem.findall("Item/Filename"))
    movement = elem.find("Values/Movement")
    records[guid] = AssetRecord(
        guid=guid,
        name=standard.findtext("Name") or "",
        template=elem.findtext("Template") or "",
        base_guid=base_guid,
        variations=variations,
        rotation_speed=_float_text(movement, "RotationSpeed", guid),
        spot_turn_speed=_float_text(movement, "SpotTurnRotationSpeed", guid),
    )


def _source_stamp(path: Path) -> tuple[int, int]:
    """Return ``(size, mtime_ns)`` of the source file."""
    try:
        stat = path.stat()
    except FileNotFoundError as exc:
        raise MissingFileError("assets.xml not found", path=str(path)) from exc
    except OSError as exc:
        raise ReadError(f"cannot stat assets.xml: {exc}", path=str(path)) from exc
    return stat.st_size, stat.st_mtime_ns


def _read_cache(cache_file: Path) -> dict[str, object] | None:
    """Return the parsed cache JSON when it exists and has the current version, otherwise ``None``."""
    try:
        raw = json.loads(cache_file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        log.warning("asset index cache %s unreadable, rebuilding: %s", cache_file, exc)
        return None
    if not isinstance(raw, dict) or raw.get("version") != CACHE_VERSION:
        return None
    return {str(k): v for k, v in raw.items()}


def _decode_records(raw: dict[str, object], cache_file: Path) -> dict[int, AssetRecord] | None:
    """Decode the cached rows, or ``None`` when they are malformed."""
    rows = raw.get("records")
    if not isinstance(rows, list):
        return None
    records: dict[int, AssetRecord] = {}
    try:
        for guid, name, template, base, variations, rot, spot in rows:
            records[int(guid)] = AssetRecord(
                guid=int(guid),
                name=str(name),
                template=str(template),
                base_guid=None if base is None else int(base),
                variations=None if variations is None else tuple(str(v) for v in variations),
                rotation_speed=None if rot is None else float(rot),
                spot_turn_speed=None if spot is None else float(spot),
            )
    except (TypeError, ValueError) as exc:
        log.warning("asset index cache %s is malformed, rebuilding: %s", cache_file, exc)
        return None
    return records
