"""Collects ``MENU_ITEMS`` of all operator modules and draws them."""

from __future__ import annotations

import importlib
import logging
from typing import TYPE_CHECKING

from ...registration.discovery import discover_attribute
from .menu_item import MenuItem

if TYPE_CHECKING:
    from bpy.types import UILayout

log = logging.getLogger(__name__)

_OPERATORS_PACKAGE = __package__.rsplit(".", 1)[0] + ".operators"


def collect_items(menu: str) -> list[MenuItem]:
    """All ``MenuItem`` of ``menu`` found in ``ui/operators`` modules, sorted by (order, text)."""
    package = importlib.import_module(_OPERATORS_PACKAGE)
    items: list[MenuItem] = []
    for _module, value in discover_attribute(package, "MENU_ITEMS"):
        items.extend(item for item in value if isinstance(item, MenuItem) and item.menu == menu)  # type: ignore[attr-defined]
    return sorted(items, key=lambda item: (item.order, item.text))


def draw_items(layout: UILayout, menu: str) -> None:
    """Draw the entries of ``menu``; a failure draws a single error label instead of breaking the menu."""
    try:
        for item in collect_items(menu):
            layout.operator(item.operator, text=item.text, icon=item.icon)
    except Exception:
        log.exception("drawing the Anno %s menu failed", menu)
        layout.label(text="Anno menu error (see log)", icon="ERROR")
