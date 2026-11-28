"""Typed errors of the core layer. Every error carries the file path and element uid when known."""

from __future__ import annotations


class AnnoError(Exception):
    """Base class of all addon errors."""

    def __init__(self, message: str, *, path: str | None = None, uid: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.path = path
        self.uid = uid

    def __str__(self) -> str:
        where = f" [{self.path}]" if self.path else ""
        return f"{self.message}{where}"


class ReadError(AnnoError):
    """A file could not be read or decoded."""


class WriteError(AnnoError):
    """A domain object could not be encoded or written."""


class MissingFileError(AnnoError):
    """A referenced file does not exist in any file source."""


class SchemaError(AnnoError):
    """The schema data is inconsistent or an unknown spec was requested."""


class UnsupportedError(AnnoError):
    """A feature that is designed but not implemented in this version."""


class ExportBlockedError(AnnoError):
    """Validation found errors, so the export was not written."""
