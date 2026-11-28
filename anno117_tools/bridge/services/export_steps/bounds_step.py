"""Bounding box computation step (stub until T33)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ....core.domain.asset_document import ModelAsset

if TYPE_CHECKING:
    from ...mapping.extract_context import ExtractContext


def compute_bounds(asset: ModelAsset, ctx: ExtractContext) -> ModelAsset:
    """Return the asset with up-to-date bounding boxes. Stub: returns ``asset`` unchanged."""
    return asset
