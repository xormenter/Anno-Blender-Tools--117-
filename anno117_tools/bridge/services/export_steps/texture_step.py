"""Texture export planning step (stub until T31)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import PlannedFile

if TYPE_CHECKING:
    from ...mapping.extract_context import ExtractContext


def plan_textures(ctx: ExtractContext) -> list[PlannedFile]:
    """Files for the images in ``ctx.image_exports``. Stub: plans nothing."""
    return []
