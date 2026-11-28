"""Texture fix-it: copy an outside image file into the mod folder."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import bpy

from ....core.domain.data_path import DataPath
from ....core.errors import AnnoError
from ...materials.image_loader import is_placeholder
from ...services.project_service import ProjectService
from ..bridge_rules import _outside, image_file, slot_materials
from ._objects import object_of

if TYPE_CHECKING:
    from bpy.types import Context

    from ....core.validation.issue import Issue


def copy_into_mod(context: Context, issue: Issue) -> None:
    """Copy each outside texture file to ``<mod>/<folder of its game path>/<file name>`` and relink the image."""
    project = ProjectService(context)
    mod = project.mod_root
    if mod is None:
        raise AnnoError("Set a mod folder first")
    obj = object_of(context, issue)
    for mat in slot_materials(obj):
        for item in mat.anno.element.fields:
            image = item.image
            if image is None or is_placeholder(image) or not str(image.anno.data_path):
                continue
            source = image_file(image)
            if source is None or not _outside(source, project):
                continue
            folder = DataPath.of(str(image.anno.data_path)).parent.text
            target = mod.joinpath(*folder.split("/")) / source.name if folder else mod / source.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            image.filepath = str(Path(target))
            image.reload()
            bpy.context.view_layer.update()


FIXES: dict[str, Callable[[Context, Issue], None]] = {"texture.copy_into_mod": copy_into_mod}
