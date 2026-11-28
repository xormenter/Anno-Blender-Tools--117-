"""Generic module discovery for bridge/ui (no bpy import). Core must not import this."""

from __future__ import annotations

import importlib
import pkgutil
from types import ModuleType


def walk_modules(package: ModuleType) -> list[ModuleType]:
    """Import and return every module below ``package`` (import errors propagate)."""
    modules: list[ModuleType] = []
    path = getattr(package, "__path__", None)
    if path is None:
        return modules
    for info in pkgutil.walk_packages(path, prefix=package.__name__ + "."):
        modules.append(importlib.import_module(info.name))
    return modules


def discover_attribute(package: ModuleType, attr: str) -> list[tuple[ModuleType, object]]:
    """Return ``(module, value)`` for every module below ``package`` that defines ``attr``."""
    return [(module, getattr(module, attr)) for module in walk_modules(package) if hasattr(module, attr)]
