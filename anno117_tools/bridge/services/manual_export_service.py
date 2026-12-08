"""ManualExportService: write one model's meshes or one texture to a data path the user chose.

The asset export never writes rdm or dds files; this is the only place that does.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import bpy

from ...core.domain.data_path import DataPath
from ...core.errors import ExportBlockedError
from ...core.schema.field_spec import FieldKind
from ...core.validation.issue import Severity
from .. import kinds
from ..mapping.extract_context import ExtractContext, ImageExport, MeshExport
from ..mapping.model_mesh_flow import export_model_mesh
from ..mapping.part_mapper import asset_root_of
from ..properties.field_access import set_scalar
from .export_service import ExportService, destination_of, plan_mesh
from .export_steps import PlannedFile, texture_step
from .project_service import ProjectService

if TYPE_CHECKING:
    from bpy.types import Context, Image, Mesh, Object

UNEXPORTED_KEY = "anno_unexported"  # image custom property: assigned in Blender, no dds written yet
_MODEL_KINDS = (kinds.MODEL, kinds.CLOTH)
_LOD0 = "_lod0"


def mesh_object_of(obj: Object) -> Object:
    """The object holding the mesh and LOD list of a model (the mesh child of a skinned model's armature)."""
    if obj.type != "ARMATURE":
        return obj
    return next((c for c in obj.children if c.type == "MESH" and c.anno.kind == kinds.NONE), obj)


def model_data_path(obj: Object) -> str:
    """The rdm path the model refers to now ("" for a mesh that never had a file)."""
    mesh_obj = mesh_object_of(obj)
    for item in mesh_obj.anno.model.lods:
        if int(item.lod) == 0:
            return str(item.data_path)
    return str(mesh_obj.data.anno.data_path)


def _levels(mesh_obj: Object) -> dict[int, tuple[Mesh | None, str]]:
    """lod level -> (loaded mesh or None, current rdm path or "")."""
    model = mesh_obj.anno.model
    out: dict[int, tuple[Mesh | None, str]] = {int(i.lod): (i.mesh, str(i.data_path)) for i in model.lods}
    if not out:
        return {0: (mesh_obj.data, str(mesh_obj.data.anno.data_path))}
    active = int(model.active_lod)
    if all(mesh != mesh_obj.data for mesh, _ in out.values()):
        out[active] = (mesh_obj.data, out.get(active, (None, ""))[1])
    return out


def _lod_path(lod0: DataPath, level: int) -> DataPath:
    if level == 0:
        return lod0
    marker = lod0.text.rfind(_LOD0)
    if marker < 0:
        raise ExportBlockedError(f"the model has several LODs, so the file name needs '{_LOD0}'", path=lod0.text)
    return DataPath.of(f"{lod0.text[:marker]}_lod{level}{lod0.text[marker + len(_LOD0) :]}")


class ManualExportService:
    """Writes into the mod folder and repoints the Blender data to the new files."""

    def __init__(self, context: Context) -> None:
        self.context = context
        self.project = ProjectService(context)

    def export_mesh(self, obj: Object, path_text: str, *, override_game: bool = False) -> list[DataPath]:
        """Write every LOD of ``obj`` below ``path_text`` (LOD 0). Edited meshes are encoded, others copied."""
        lod0 = DataPath.of(path_text.strip())
        if not lod0.text or lod0.suffix != ".rdm":
            raise ExportBlockedError("choose a data path ending in .rdm", path=path_text)
        root = asset_root_of(obj)
        mesh_obj = mesh_object_of(obj)
        ctx = self._context()
        export_model_mesh(mesh_obj, ctx.load(obj.anno.element), ctx)
        errors = [i for i in ctx.issues if i.severity == Severity.ERROR]
        if errors:
            raise ExportBlockedError(errors[0].message)
        levels = _levels(mesh_obj)
        targets = {level: _lod_path(lod0, level) for level in levels}
        planned: list[PlannedFile] = []
        fs = self.project.file_system()
        for level, (mesh, old) in sorted(levels.items()):
            edited: MeshExport | None = next((e for e in ctx.mesh_exports if mesh is not None and e.mesh == mesh), None)
            if edited is not None:
                edited.data_path = targets[level]
                planned.append(plan_mesh(edited))
            elif old:
                planned.append(PlannedFile(targets[level], fs.read(DataPath.of(old).with_suffix(".rdm"))))
            else:
                raise ExportBlockedError(f"LOD {level} of {obj.name} has no geometry to write")
        written = self._write(planned, override_game)
        self._repoint(root, mesh_obj, levels, targets)
        return written

    def export_texture(self, image: Image, path_text: str, *, override_game: bool = False) -> list[DataPath]:
        """Encode ``image`` to ``<path>_0.dds`` and point every material using it at ``path_text`` (.psd)."""
        text = path_text.strip()
        if text.lower().endswith(".dds"):
            text = text[:-4].removesuffix("_0") + ".psd"
        path = DataPath.of(text)
        if not path.text or path.suffix != ".psd":
            raise ExportBlockedError("choose a data path ending in .psd (or .dds)", path=path_text)
        ctx = self._context()
        ctx.image_exports.append(ImageExport(path, image, str(image.anno.role) or "diffuse"))
        previous = str(image.anno.source_hash)
        image.anno.source_hash = ""  # always encode, also an unedited image going to a new path
        try:
            written = self._write(texture_step.plan_textures(ctx), override_game)
        except Exception:
            image.anno.source_hash = previous
            raise
        image.anno.data_path = path.text
        if UNEXPORTED_KEY in image:
            del image[UNEXPORTED_KEY]
        for mat in bpy.data.materials:
            for item in mat.anno.element.fields:
                if item.image == image and FieldKind(item.kind) is FieldKind.PATH:
                    item.string_value = path.text
                    item.text_override = ""
        return written

    def _context(self) -> ExtractContext:
        return ExtractContext(
            registry=self.project.registry(),
            mappers=self.project.mappers(),
            settings=self.project.settings,
            depsgraph=self.context.evaluated_depsgraph_get(),
        )

    def _write(self, planned: list[PlannedFile], override_game: bool) -> list[DataPath]:
        target_root = ExportService(self.context).target_root(None)
        game = self.project.game_dir
        if game is not None and not override_game:
            for item in planned:
                if destination_of(game, item.data_path).is_file():
                    raise ExportBlockedError(
                        f"{item.data_path.text} is a game file; choose a new path or allow the override",
                        path=item.data_path.text,
                    )
        written, skipped = ExportService.write_files(planned, target_root)
        return [*written, *skipped]

    @staticmethod
    def _repoint(
        root: Object, source: Object, levels: dict[int, tuple[Any, str]], targets: dict[int, DataPath]
    ) -> None:
        """Point ``source`` and every model sharing its LOD 0 mesh at the new files."""
        base = levels.get(0, (None, ""))[0]
        for obj in list(bpy.data.objects):
            if str(obj.anno.kind) not in _MODEL_KINDS:
                continue
            mesh_obj = mesh_object_of(obj)
            shares = base is not None and (
                mesh_obj.data == base or any(i.mesh == base for i in mesh_obj.anno.model.lods)
            )
            if mesh_obj != source and not shares:
                continue
            for item in mesh_obj.anno.model.lods:
                if int(item.lod) in targets:
                    item.data_path = targets[int(item.lod)].text
            for level, (mesh, _) in levels.items():
                if mesh is not None:
                    mesh.anno.data_path = targets[level].text
            if 0 in targets:
                field = obj.anno.element.fields.get("FileName")
                if field is not None:
                    field.string_value = targets[0].text
                    field.text_override = ""
                else:
                    set_scalar(obj.anno.element.fields, "FileName", FieldKind.STRING, targets[0].text)
