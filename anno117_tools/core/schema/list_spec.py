from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ListSpec:
    key: str  # container tag ("Models") or, without container, the repeated item tag ("Track")
    container: bool
    item_tag: str  # "Config", "i", "Track", "BuildBlocker"…
    item_specs: tuple[str, ...]  # candidate element specs; Config items are chosen by ConfigType
    ordered: bool = True
