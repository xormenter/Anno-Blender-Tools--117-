"""ImageLoader: loads the dds of a texture reference into a Blender Image (06 §5, G4)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import bpy

from ...core.domain.data_path import DataPath
from ...core.validation.issue import Severity
from ...core.vfs.path_resolver import texture_candidates
from ..error_log import report_error

if TYPE_CHECKING:
    from ..mapping.build_context import BuildContext

log = logging.getLogger(__name__)

MISSING_IMAGE_NAME = "AnnoMissingTexture"
PLACEHOLDER_KEY = "_anno_placeholder"
_SRGB_ROLES = frozenset({"diffuse"})


def is_placeholder(image: bpy.types.Image) -> bool:
    """True for the shared magenta stand-in of missing textures."""
    return bool(image.get(PLACEHOLDER_KEY, False))


class ImageLoader:
    """Resolves texture references through the build context's file system."""

    def __init__(self, ctx: BuildContext) -> None:
        self.ctx = ctx

    def load(self, reference_text: str, role: str) -> bpy.types.Image | None:
        """Image for ``reference_text`` (quality preference, G4), or the magenta placeholder when nothing exists.

        Returns None for an empty reference. Failures while reading are logged and give the placeholder.
        """
        text = reference_text.strip()
        if not text:
            return None
        key = DataPath.of(text)
        cached = self.ctx.images.get(key)
        if cached is not None:
            return cached
        for existing in bpy.data.images:
            if existing.anno.data_path and DataPath.of(str(existing.anno.data_path)) == key:
                self.ctx.images[key] = existing
                return existing
        quality = self.ctx.settings.texture_quality
        for candidate in texture_candidates(text, quality):
            if not self.ctx.fs.exists(candidate):
                continue
            real = self.ctx.fs.real_path(candidate)
            if real is None:
                continue
            try:
                image = bpy.data.images.load(str(real), check_existing=True)
            except RuntimeError:
                report_error(f"cannot load texture {candidate} ({real})", logger=log)
                continue
            self._configure(image, text, role)
            self.ctx.images[key] = image
            self.ctx.track(image)
            return image
        self.ctx.add_issue(Severity.WARNING, "texture.missing", f"Texture not found: {text}", path=text)
        return self._placeholder()

    @staticmethod
    def _configure(image: bpy.types.Image, text: str, role: str) -> None:
        image.colorspace_settings.name = "sRGB" if role in _SRGB_ROLES else "Non-Color"
        image.anno.data_path = text
        image.anno.role = role

    def _placeholder(self) -> bpy.types.Image:
        image = bpy.data.images.get(MISSING_IMAGE_NAME)
        if image is None or not is_placeholder(image):
            image = bpy.data.images.new(MISSING_IMAGE_NAME, 1, 1)
            image.pixels = (1.0, 0.0, 1.0, 1.0)
            image[PLACEHOLDER_KEY] = True
            self.ctx.track(image)
        return image
