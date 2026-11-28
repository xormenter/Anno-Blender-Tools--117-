"""Discovery of the fix-its: every module of ``fixes/`` (not starting with ``_``) that defines ``FIXES``."""

from __future__ import annotations

import importlib
import logging
import pkgutil
from collections.abc import Callable
from typing import TYPE_CHECKING

from ...core.errors import SchemaError

if TYPE_CHECKING:
    from bpy.types import Context

    from ...core.validation.issue import Issue

log = logging.getLogger(__name__)

FixFunction = Callable[["Context", "Issue"], None]


def discover_fixes() -> dict[str, FixFunction]:
    """All fix-its by id. A module that fails to import is logged and skipped; a duplicate id is a ``SchemaError``."""
    from . import fixes

    found: dict[str, FixFunction] = {}
    for info in pkgutil.iter_modules(fixes.__path__):
        if info.name.startswith("_"):
            continue
        try:
            module = importlib.import_module(f"{fixes.__name__}.{info.name}")
        except Exception:
            log.exception("cannot import fix module %s", info.name)
            continue
        for fix_id, function in getattr(module, "FIXES", {}).items():
            if fix_id in found:
                raise SchemaError(f"fix id {fix_id!r} is defined twice", path=info.name)
            found[fix_id] = function
    return found


def find_fix(fix_id: str) -> FixFunction | None:
    """The fix-it registered as ``fix_id``, None when unknown."""
    return discover_fixes().get(fix_id)
