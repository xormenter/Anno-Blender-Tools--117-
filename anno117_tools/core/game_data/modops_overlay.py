"""Asset records contributed by a mod's ``assets*.xml`` ModOps patches.

Supported (everything else lands in ``skipped()``):

* ``add`` / ``addNextSibling`` / ``addPrevSibling`` with ``<Asset>`` content and no ``GUID`` attribute: new records.
* Ops with ``GUID="a,b"`` (no ``Condition``) on ``/Values/Object/Variations`` (``replace`` sets the list, ``add``
  appends the ``Filename`` values, ``remove`` empties it, also for ``.../Variations/Item...`` paths),
  ``/Values/Standard/Name`` (``replace``) and ``/Values/Movement`` (``merge``/``replace``/``add`` set the given speeds).
* The legacy attribute style ``<ModOp Add="/Path">`` is read like ``Type="add" Path="/Path"``.
* ``<Include File="...">`` relative to the including file, only inside the mod folder, each file read once.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
from xml.etree import ElementTree
from xml.parsers import expat

from .asset_record import AssetRecord
from .content_hash import file_digest

log = logging.getLogger(__name__)

_LEGACY_TYPES = ("Add", "Replace", "Remove", "Merge", "AddNextSibling", "AddPrevSibling")
_ADD_TYPES = frozenset({"add", "addnextsibling", "addprevsibling"})
_VARIATIONS = "Values/Object/Variations"
_NAME = "Values/Standard/Name"
_MOVEMENT = "Values/Movement"


class ModOpsOverlay:
    """Read-only records from a mod folder's asset patches."""

    __slots__ = ("_digests", "_records", "_skipped")

    def __init__(
        self,
        records: Mapping[int, AssetRecord],
        skipped: tuple[str, ...],
        digests: Mapping[str, str],
    ) -> None:
        """Create the overlay from already-built data."""
        self._records: Mapping[int, AssetRecord] = MappingProxyType(dict(records))
        self._skipped = skipped
        self._digests: Mapping[str, str] = MappingProxyType(dict(digests))

    @staticmethod
    def read(mod_root: Path, vanilla: Callable[[int], AssetRecord | None]) -> ModOpsOverlay:
        """Read every ``assets*.xml`` below ``mod_root`` (root and ``data/``); bad files are logged, not raised."""
        reader = _Reader(mod_root, vanilla)
        for path in _find_files(mod_root):
            reader.read_file(path)
        for line in reader.skipped:
            log.info("modops skipped: %s", line)
        return ModOpsOverlay(reader.records, tuple(reader.skipped), reader.digests)

    def records(self) -> Mapping[int, AssetRecord]:
        """Records added or edited by the patches, by GUID."""
        return self._records

    def skipped(self) -> tuple[str, ...]:
        """One line per unsupported operation."""
        return self._skipped

    def digests(self) -> Mapping[str, str]:
        """Content digest of every patch file read, keyed by posix path relative to the mod folder."""
        return self._digests

    def is_current(self, mod_root: Path) -> bool:
        """Whether ``mod_root`` has the same patch files with the same content."""
        return dict(ModOpsOverlay.read(mod_root, _no_vanilla).digests()) == dict(self._digests)


def _no_vanilla(_guid: int) -> AssetRecord | None:
    return None


def _find_files(mod_root: Path) -> list[Path]:
    found: dict[str, Path] = {}
    for base, pattern in ((mod_root, "*"), (mod_root / "data", "**/*")):
        if not base.is_dir():
            continue
        for path in base.glob(pattern):
            name = path.name.lower()
            if name.startswith("assets") and name.endswith(".xml") and path.is_file():
                found[path.as_posix()] = path
    return [found[key] for key in sorted(found)]


class _Reader:
    def __init__(self, mod_root: Path, vanilla: Callable[[int], AssetRecord | None]) -> None:
        self.root = mod_root.resolve()
        self.vanilla = vanilla
        self.records: dict[int, AssetRecord] = {}
        self.skipped: list[str] = []
        self.digests: dict[str, str] = {}
        self._seen: set[Path] = set()

    def read_file(self, path: Path) -> None:
        resolved = path.resolve()
        if resolved in self._seen:
            return
        self._seen.add(resolved)
        rel = resolved.relative_to(self.root).as_posix()
        try:
            self.digests[rel] = file_digest(resolved)
            root, lines = _parse(resolved)
        except (OSError, expat.ExpatError) as exc:
            log.warning("modops: cannot read %s: %s", resolved, exc)
            return
        self._walk(root, resolved, rel, lines)

    def _walk(
        self, parent: ElementTree.Element, source: Path, rel: str, lines: Mapping[ElementTree.Element, int]
    ) -> None:
        for elem in list(parent):
            if elem.tag == "ModOp":
                self._modop(elem, rel, lines.get(elem, 0))
            elif elem.tag == "Include":
                self._include(elem, source, rel, lines.get(elem, 0))
            else:
                self._walk(elem, source, rel, lines)

    def _include(self, elem: ElementTree.Element, source: Path, rel: str, line: int) -> None:
        name = elem.get("File", "")
        target = (source.parent / name).resolve()
        if not name or not target.is_relative_to(self.root):
            self.skipped.append(f"{rel}:{line} Include File={name} (outside mod folder)")
        elif not target.is_file():
            self.skipped.append(f"{rel}:{line} Include File={name} (missing)")
        else:
            self.read_file(target)

    def _modop(self, op: ElementTree.Element, rel: str, line: int) -> None:
        kind = op.get("Type", "")
        path = op.get("Path", "")
        if not kind:
            for legacy in _LEGACY_TYPES:
                if op.get(legacy) is not None:
                    kind, path = legacy, op.get(legacy, "")
                    break
        kind = kind.lower()
        norm = path.strip().strip("/")
        guid_attr = op.get("GUID")
        ok = False
        if op.get("Condition") is None:
            if guid_attr is None:
                ok = kind in _ADD_TYPES and self._new_assets(op)
            else:
                ok = self._edit(op, kind, norm, guid_attr)
        if not ok:
            self.skipped.append(f"{rel}:{line} ModOp Type={op.get('Type', kind)} Path={path}")

    def _new_assets(self, op: ElementTree.Element) -> bool:
        assets = op.findall("Asset")
        for asset in assets:
            record = _asset_record(asset)
            if record is not None:
                self.records[record.guid] = record
        return bool(assets)

    def _edit(self, op: ElementTree.Element, kind: str, path: str, guid_attr: str) -> bool:
        try:
            guids = [int(part) for part in guid_attr.split(",") if part.strip()]
        except ValueError:
            return False
        change = _change(op, kind, path)
        if change is None or not guids:
            return False
        for guid in guids:
            base = self.records.get(guid) or self.vanilla(guid) or AssetRecord(guid)
            self.records[guid] = change(base)
        return True


def _change(op: ElementTree.Element, kind: str, path: str) -> Callable[[AssetRecord], AssetRecord] | None:
    """Return the record edit for one supported op, or ``None``."""
    if path == _VARIATIONS or path.startswith(_VARIATIONS + "/"):
        items = tuple(_filenames(op))
        if kind == "remove":
            return lambda rec: replace(rec, variations=())
        if path != _VARIATIONS:
            return None
        if kind == "replace":
            return lambda rec: replace(rec, variations=items)
        if kind == "add":
            return lambda rec: replace(rec, variations=(rec.variations or ()) + items)
    elif path == _NAME and kind == "replace":
        name = (op.text or "").strip() or next((c.text or "" for c in op), "").strip()
        return lambda rec: replace(rec, name=name)
    elif path == _MOVEMENT and kind in ("merge", "replace", "add"):
        rot, spot = _float(op.findtext("RotationSpeed")), _float(op.findtext("SpotTurnRotationSpeed"))
        return lambda rec: replace(
            rec,
            rotation_speed=rot if rot is not None else rec.rotation_speed,
            spot_turn_speed=spot if spot is not None else rec.spot_turn_speed,
        )
    return None


def _filenames(elem: ElementTree.Element) -> Iterator[str]:
    for node in elem.iter("Filename"):
        if node.text and node.text.strip():
            yield node.text.strip()


def _float(text: str | None) -> float | None:
    try:
        return float(text) if text is not None else None
    except ValueError:
        return None


def _asset_record(asset: ElementTree.Element) -> AssetRecord | None:
    standard = asset.find("Values/Standard")
    if standard is None:
        return None
    try:
        guid = int((standard.findtext("GUID") or "").strip())
    except ValueError:
        return None
    base_text = (standard.findtext("BaseAssetGUID") or asset.findtext("BaseAssetGUID") or "").strip()
    try:
        base_guid = int(base_text) if base_text else None
    except ValueError:
        base_guid = None
    variations = asset.find(_VARIATIONS)
    return AssetRecord(
        guid=guid,
        name=(standard.findtext("Name") or "").strip(),
        template=(asset.findtext("Template") or "").strip(),
        base_guid=base_guid,
        variations=None if variations is None else tuple(_filenames(variations)),
        rotation_speed=_float(asset.findtext("Values/Movement/RotationSpeed")),
        spot_turn_speed=_float(asset.findtext("Values/Movement/SpotTurnRotationSpeed")),
    )


def _parse(path: Path) -> tuple[ElementTree.Element, dict[ElementTree.Element, int]]:
    """Parse ``path`` into an element tree, remembering the start line of every element."""
    parser = expat.ParserCreate()
    root = ElementTree.Element("root")
    stack = [root]
    lines: dict[ElementTree.Element, int] = {}
    last: list[ElementTree.Element | None] = [None]

    def start(tag: str, attrs: dict[str, str]) -> None:
        elem = ElementTree.SubElement(stack[-1], tag, attrs)
        lines[elem] = parser.CurrentLineNumber
        stack.append(elem)
        last[0] = None

    def end(_tag: str) -> None:
        last[0] = stack.pop()

    def text(data: str) -> None:
        prev = last[0]
        if prev is not None:
            prev.tail = (prev.tail or "") + data
        else:
            stack[-1].text = (stack[-1].text or "") + data

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = text
    parser.Parse(path.read_bytes(), True)
    return root, lines
