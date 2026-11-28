"""Read a whole asset (cfg + optional ifo and fc siblings) and serialize it back to file bytes."""

from __future__ import annotations

import logging

from ..domain.asset_document import AssetDocument, FileType, ModelAsset
from ..domain.data_path import DataPath
from ..schema.schema_registry import SchemaRegistry
from ..validation.issue import Issue, Severity
from ..vfs.file_source import FileSource
from .document_codec import DocumentCodec

log = logging.getLogger(__name__)

LARGE_FILE_BYTES = 20 * 1024 * 1024  # B8: larger files are still read, with a warning
SIBLINGS: tuple[tuple[str, FileType], ...] = ((".ifo", FileType.IFO), (".fc", FileType.FC))  # B6: never .cf7


def _read_bytes(fs: FileSource, path: DataPath) -> bytes:
    data = fs.read(path)
    if len(data) > LARGE_FILE_BYTES:
        log.warning("%s is large (%d bytes); reading anyway", path, len(data))
    return data


def read_asset(
    fs: FileSource, cfg_path: DataPath, registry: SchemaRegistry, issues: list[Issue] | None = None
) -> ModelAsset:
    """Read ``cfg_path`` and its ``.ifo`` / ``.fc`` siblings when they exist.

    A cfg that cannot be read raises (MissingFileError, ReadError, SchemaError). A sibling that fails is logged,
    reported in ``issues`` (code ``asset.sibling_unreadable``) and left out (``None``).
    """
    codec = DocumentCodec(registry)
    graphics = codec.read(_read_bytes(fs, cfg_path), FileType.CFG)
    parts: dict[FileType, AssetDocument | None] = {}
    for suffix, file_type in SIBLINGS:
        path = cfg_path.with_suffix(suffix)
        parts[file_type] = None
        if not fs.exists(path):
            continue
        try:
            parts[file_type] = codec.read(_read_bytes(fs, path), file_type)
        except Exception as exc:
            log.exception("could not read %s; left out of the asset", path)
            if issues is not None:
                issues.append(Issue(Severity.ERROR, "asset.sibling_unreadable", f"{path}: {exc}", path=str(path)))
    return ModelAsset(data_path=cfg_path, graphics=graphics, info=parts[FileType.IFO], feedback=parts[FileType.FC])


def asset_files(asset: ModelAsset, registry: SchemaRegistry) -> dict[DataPath, bytes]:
    """File bytes of every part the asset has (cfg always, ifo / fc when present). Raises WriteError."""
    codec = DocumentCodec(registry)
    out: dict[DataPath, bytes] = {asset.data_path: codec.write(asset.graphics)}
    if asset.info is not None:
        out[asset.data_path.with_suffix(".ifo")] = codec.write(asset.info)
    if asset.feedback is not None:
        out[asset.data_path.with_suffix(".fc")] = codec.write(asset.feedback)
    return out
