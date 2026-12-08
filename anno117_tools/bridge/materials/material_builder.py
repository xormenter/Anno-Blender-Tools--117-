"""MaterialBuilder: MATERIAL Element <-> Blender Material (06 §4, §5)."""

from __future__ import annotations

import dataclasses
import hashlib
import logging
from typing import TYPE_CHECKING

import bpy

from ...core.domain.data_path import DataPath
from ...core.infra.text_escape import escape_text, unescape_text
from ...core.materials.preview_semantics import texture_role
from ...core.schema.field_spec import FieldKind
from ...core.validation.issue import Severity
from ..mapping.extract_context import ImageExport
from ..properties.field_access import find_field
from .image_loader import ImageLoader, is_placeholder
from .preview_node_group_factory import PreviewNodeGroupFactory

if TYPE_CHECKING:
    from ...core.domain.element import Element
    from ...core.materials.material_schema import ShaderSchema
    from ...core.materials.shader_catalog import ShaderCatalog
    from ..mapping.build_context import BuildContext
    from ..mapping.extract_context import ExtractContext

log = logging.getLogger(__name__)

DEFAULT_NAME = "AnnoMaterial"
_TEXTURE_ROLE_BY_PATH_ROLE = "texture"


def element_key(element: Element) -> str:
    """Dedupe key: hash of the element without its uid."""
    plain = dataclasses.replace(element, uid="")
    return hashlib.sha1(repr(plain).encode("utf-8", "backslashreplace")).hexdigest()


class MaterialBuilder:
    """Builds Blender materials from MATERIAL elements and extracts them back."""

    def build(self, element: Element, ctx: BuildContext, catalog: ShaderCatalog | None) -> bpy.types.Material:
        """Material for ``element`` (identical elements share one material)."""
        key = element_key(element)
        cached = ctx.materials.get(key)
        if cached is not None:
            return cached
        raw_name = element.value("Name", "")
        name = escape_text(raw_name) if isinstance(raw_name, str) and raw_name else DEFAULT_NAME
        mat = bpy.data.materials.new(ctx.unique_name(name))
        ctx.track(mat)
        ctx.materials[key] = mat
        ctx.store(element, mat.anno.element)
        factory = PreviewNodeGroupFactory(catalog)
        self._load_textures(element, mat, ctx, catalog)
        mat.anno.generated_tree = True
        try:
            factory.rebuild(mat)
        except Exception:
            log.exception("preview tree of material %s (uid %s) failed", mat.name, element.uid)
            ctx.add_issue(Severity.WARNING, "material.preview_failed", f"Preview of {mat.name} failed", uid=element.uid)
        return mat

    def _load_textures(
        self, element: Element, mat: bpy.types.Material, ctx: BuildContext, catalog: ShaderCatalog | None
    ) -> None:
        loader = ImageLoader(ctx)
        spec = ctx.registry.spec(element.spec)
        sid = element.value("ShaderID", None)
        schema = catalog.shader(int(sid)) if catalog is not None and isinstance(sid, int) else None
        texture_keys = {f.key for f in spec.fields if f.path_role == _TEXTURE_ROLE_BY_PATH_ROLE}
        for fv in element.fields:
            if fv.key not in texture_keys or not isinstance(fv.value, str):
                continue
            if not self._enabled(element, schema, fv.key):
                continue
            item = find_field(mat.anno.element.fields, fv.key)
            if item is None:
                continue
            try:
                item.image = loader.load(fv.value, texture_role(fv.key))
            except Exception:
                log.exception("texture %s of material %s failed", fv.value, mat.name)
                ctx.add_issue(Severity.WARNING, "texture.failed", f"Cannot load texture {fv.value}", uid=element.uid)

    @staticmethod
    def _enabled(element: Element, schema: ShaderSchema | None, key: str) -> bool:
        param = schema.param(key) if schema is not None else None
        define = param.enable_define if param is not None else None
        if not define:
            return True
        value = element.value(define, None)
        return value is None or value != 0

    def extract(self, mat: bpy.types.Material, ctx: ExtractContext, asset_dir: DataPath | None = None) -> Element:
        """Element of ``mat``; texture fields whose image changed get the image's path (and an ImageExport).

        New images (no ``anno.data_path``) get ``<asset_dir>/maps/<image>_<role>.psd``. The node tree is never read.
        """
        fields = mat.anno.element.fields
        base = asset_dir if asset_dir is not None else DataPath("")
        for item in fields:
            image = item.image
            if image is None or FieldKind(item.kind) is not FieldKind.PATH or is_placeholder(image):
                continue
            key = str(item.name)
            current = unescape_text(str(item.string_value))
            known = str(image.anno.data_path)
            if known and known == current and not image.is_dirty and not image.get("anno_unexported"):
                continue
            role = str(image.anno.role) or texture_role(key)
            if known:
                new_path = known
            else:
                stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in image.name.rsplit(".", 1)[0])
                new_path = base.join("maps", f"{stem}_{role}.psd").text
            if new_path != current:
                item.string_value = escape_text(new_path)
                item.text_override = ""
            image.anno.data_path = new_path
            image.anno.role = role
            if not known:
                image["anno_unexported"] = True
            if image.is_dirty or image.get("anno_unexported"):
                ctx.image_exports.append(ImageExport(DataPath.of(new_path), image, role))
        return ctx.load(mat.anno.element)
