"""GUID to name/template index built from the game's ``assets.xml``.

The file is about 46 MB, so it is streamed with ``iterparse`` and every ``Asset`` is cleared after it is read.
The result is cached as JSON next to the caller's cache file, keyed by the source size and mtime.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from xml.etree import ElementTree

from ..errors import MissingFileError, ReadError

log = logging.getLogger(__name__)

CACHE_VERSION = 1


class AssetIndex:
    """Read-only lookup of asset GUIDs to their editor name and template."""

    def __init__(self, entries: dict[int, tuple[str, str]]) -> None:
        """Create the index from ``guid -> (name, template)``."""
        self._entries: dict[int, tuple[str, str]] = dict(entries)
        self._keys: tuple[int, ...] = tuple(sorted(self._entries))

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
        entries: dict[int, tuple[str, str]] = {}
        try:
            for _event, elem in ElementTree.iterparse(assets_xml, events=("end",)):
                if elem.tag == "Asset":
                    _collect(elem, entries, assets_xml)
                    elem.clear()
        except ElementTree.ParseError as exc:
            raise ReadError(f"assets.xml is not valid XML: {exc}", path=str(assets_xml)) from exc
        except OSError as exc:
            raise ReadError(f"cannot read assets.xml: {exc}", path=str(assets_xml)) from exc
        log.info("asset index: %d GUIDs from %s", len(entries), assets_xml)
        return AssetIndex(entries)

    @staticmethod
    def load_or_build(assets_xml: Path, cache_file: Path) -> AssetIndex:
        """Load the cached index when size and mtime still match, otherwise build and cache it.

        A missing or unreadable cache is rebuilt. A cache that cannot be written is logged and ignored.

        Raises:
            MissingFileError: ``assets_xml`` does not exist.
            ReadError: ``assets_xml`` cannot be parsed.
        """
        stamp = _source_stamp(assets_xml)
        cached = _read_cache(cache_file, stamp)
        if cached is not None:
            log.info("asset index: loaded %d GUIDs from cache", len(cached))
            return AssetIndex(cached)
        index = AssetIndex.build(assets_xml)
        index._save(cache_file, stamp)
        return index

    def name(self, guid: int) -> str | None:
        """Return the editor name of ``guid`` or ``None`` when unknown."""
        entry = self._entries.get(guid)
        return None if entry is None else entry[0]

    def template(self, guid: int) -> str | None:
        """Return the template name of ``guid`` or ``None`` when unknown."""
        entry = self._entries.get(guid)
        return None if entry is None else entry[1]

    def search(self, text: str, limit: int = 50, template_filter: str | None = None) -> list[tuple[int, str, str]]:
        """Find assets whose name contains ``text`` (case-insensitive), ordered by GUID.

        An empty ``text`` matches every asset. ``template_filter`` keeps only assets with exactly that template.
        Returns at most ``limit`` tuples of ``(guid, name, template)``.
        """
        if limit <= 0:
            return []
        needle = text.casefold()
        found: list[tuple[int, str, str]] = []
        for guid in self._keys:
            name, template = self._entries[guid]
            if template_filter is not None and template != template_filter:
                continue
            if needle and needle not in name.casefold():
                continue
            found.append((guid, name, template))
            if len(found) >= limit:
                break
        return found

    def __contains__(self, guid: object) -> bool:
        """Return whether ``guid`` is indexed."""
        return guid in self._entries

    def __len__(self) -> int:
        """Return the number of indexed GUIDs."""
        return len(self._entries)

    def _save(self, cache_file: Path, stamp: tuple[int, int]) -> None:
        """Write the index as JSON; a write failure is logged, not raised."""
        payload: dict[str, object] = {
            "version": CACHE_VERSION,
            "size": stamp[0],
            "mtime_ns": stamp[1],
            "entries": [[guid, name, template] for guid, (name, template) in sorted(self._entries.items())],
        }
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        except OSError as exc:
            log.warning("could not write asset index cache %s: %s", cache_file, exc)


def _collect(elem: ElementTree.Element, entries: dict[int, tuple[str, str]], source: Path) -> None:
    """Add one ``Asset`` element to ``entries`` when it has a GUID."""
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
    if guid in entries:
        log.debug("duplicate GUID %d in %s, keeping the first", guid, source)
        return
    entries[guid] = (standard.findtext("Name") or "", elem.findtext("Template") or "")


def _source_stamp(path: Path) -> tuple[int, int]:
    """Return ``(size, mtime_ns)`` of the source file."""
    try:
        stat = path.stat()
    except FileNotFoundError as exc:
        raise MissingFileError("assets.xml not found", path=str(path)) from exc
    except OSError as exc:
        raise ReadError(f"cannot stat assets.xml: {exc}", path=str(path)) from exc
    return stat.st_size, stat.st_mtime_ns


def _read_cache(cache_file: Path, stamp: tuple[int, int]) -> dict[int, tuple[str, str]] | None:
    """Return the cached entries when the cache matches ``stamp``, otherwise ``None``."""
    try:
        raw = json.loads(cache_file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        log.warning("asset index cache %s unreadable, rebuilding: %s", cache_file, exc)
        return None
    if not isinstance(raw, dict):
        return None
    if raw.get("version") != CACHE_VERSION or raw.get("size") != stamp[0] or raw.get("mtime_ns") != stamp[1]:
        return None
    rows = raw.get("entries")
    if not isinstance(rows, list):
        return None
    entries: dict[int, tuple[str, str]] = {}
    try:
        for guid, name, template in rows:
            entries[int(guid)] = (str(name), str(template))
    except (TypeError, ValueError) as exc:
        log.warning("asset index cache %s is malformed, rebuilding: %s", cache_file, exc)
        return None
    return entries
