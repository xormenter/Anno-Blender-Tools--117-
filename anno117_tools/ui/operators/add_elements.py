"""Operators that add a new element to the active asset: file, decal, light, particle, dummies, info shapes."""

import logging
from pathlib import Path

import bpy
from bpy.props import EnumProperty, StringProperty

from ...bridge import kinds
from ...bridge.mapping.info_box_mapper import InfoBoxMapper
from ...bridge.mapping.info_polygon_mapper import POLYGON_SPECS
from ...bridge.mapping.new_elements import (
    new_decal,
    new_dummy,
    new_dummy_group,
    new_file,
    new_ifo_box,
    new_ifo_polygon,
    new_light,
    new_part,
    new_particle,
)
from ..menus.menu_item import MenuItem
from .context_helpers import (
    build_part,
    ensure_group,
    find_group,
    max_dummy_id,
    resolve_file,
    schema_registry,
    target_asset,
)

log = logging.getLogger(__name__)

NO_ASSET_MESSAGE = "Select an Anno asset or create one first"


class _AddOperator(bpy.types.Operator):
    """Base class: poll needs a target asset; ``add`` builds the object, errors are reported."""

    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012
    created_label = "element"

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        if target_asset(context) is None:
            cls.poll_message_set(NO_ASSET_MESSAGE)
            return False
        return True

    def add(self, context: bpy.types.Context, root: bpy.types.Object) -> bpy.types.Object:
        raise NotImplementedError

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            root = target_asset(context)
            assert root is not None
            obj = self.add(context, root)
            self.report({"INFO"}, f"Added {obj.name}")
            return {"FINISHED"}
        except Exception:
            log.exception("%s failed", self.bl_idname)
            self.report({"ERROR"}, f"Could not add the {self.created_label} (see log)")
            return {"CANCELLED"}


class ANNO_OT_add_file(_AddOperator):
    bl_idname = "anno.add_file"
    bl_label = "Add Sub-File"
    bl_description = "Add a FILE part that references another cfg"
    created_label = "file"

    filepath: StringProperty(name="Sub-File", subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.cfg", options={"HIDDEN"})

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def add(self, context: bpy.types.Context, root: bpy.types.Object) -> bpy.types.Object:
        path = Path(bpy.path.abspath(self.filepath))
        data_path, _fs = resolve_file(context, path)
        return build_part(context, new_file(schema_registry(), data_path.text, path.stem), root, root, "Files")


class ANNO_OT_add_decal(_AddOperator):
    bl_idname = "anno.add_decal"
    bl_label = "Add Decal"
    bl_description = "Add a decal plane"
    created_label = "decal"

    def add(self, context: bpy.types.Context, root: bpy.types.Object) -> bpy.types.Object:
        return build_part(context, new_decal(schema_registry()), root, root, "Decals")


class ANNO_OT_add_light(_AddOperator):
    bl_idname = "anno.add_light"
    bl_label = "Add Light"
    bl_description = "Add a point light"
    created_label = "light"

    def add(self, context: bpy.types.Context, root: bpy.types.Object) -> bpy.types.Object:
        return build_part(context, new_light(schema_registry()), root, root, "Lights")


class ANNO_OT_add_particle(_AddOperator):
    bl_idname = "anno.add_particle"
    bl_label = "Add Particle Effect"
    bl_description = "Add a particle effect"
    created_label = "particle effect"

    def add(self, context: bpy.types.Context, root: bpy.types.Object) -> bpy.types.Object:
        return build_part(context, new_particle(schema_registry()), root, root, "Particles")


def _dummy_parent(context: bpy.types.Context, root: bpy.types.Object, create: bool) -> bpy.types.Object | None:
    """The DUMMY_GROUP to add into: the active one (or its ancestor), else the first one; None if none exists."""
    current = context.active_object
    while current is not None and current != root:
        if current.anno.kind == kinds.DUMMY_GROUP:
            return current
        current = current.parent
    feedback = find_group(root, kinds.FEEDBACK_GROUP)
    if feedback is not None:
        found = next((o for o in feedback.children_recursive if o.anno.kind == kinds.DUMMY_GROUP), None)
        if found is not None:
            return found
    if not create:
        return None
    feedback = ensure_group(context, root, kinds.FEEDBACK_GROUP)
    element = new_part(schema_registry(), "FC_DummyRoot", "DummyRoot", with_transformer=False)
    return build_part(context, element, feedback, feedback, "DummyRoot", at_cursor=False)


def _next_dummy_name(root: bpy.types.Object) -> str:
    """ "Dummy", or "Dummy2", "Dummy3"... the first name no dummy below ``root`` uses (fc.duplicate_dummy_name)."""
    group = find_group(root, kinds.FEEDBACK_GROUP)
    used: set[str] = set()
    for obj in group.children_recursive if group is not None else ():
        if obj.anno.kind == kinds.DUMMY:
            item = obj.anno.element.fields.get("Name")
            if item is not None:
                used.add(str(item.string_value))
    if "Dummy" not in used:
        return "Dummy"
    number = 2
    while f"Dummy{number}" in used:
        number += 1
    return f"Dummy{number}"


class ANNO_OT_add_dummy(_AddOperator):
    bl_idname = "anno.add_dummy"
    bl_label = "Add Dummy"
    bl_description = "Add a feedback dummy to the active dummy group"
    created_label = "dummy"

    def add(self, context: bpy.types.Context, root: bpy.types.Object) -> bpy.types.Object:
        parent = _dummy_parent(context, root, create=True)
        assert parent is not None
        element = new_dummy(schema_registry(), _next_dummy_name(root), max_dummy_id(root) + 1)
        return build_part(context, element, parent, parent, "Dummies")


class ANNO_OT_add_dummy_group(_AddOperator):
    bl_idname = "anno.add_dummy_group"
    bl_label = "Add Dummy Group"
    bl_description = "Add a feedback dummy group (the first one becomes the DummyRoot)"
    created_label = "dummy group"

    def add(self, context: bpy.types.Context, root: bpy.types.Object) -> bpy.types.Object:
        parent = _dummy_parent(context, root, create=False)
        if parent is None:
            return _dummy_parent(context, root, create=True)  # type: ignore[return-value]
        element = new_dummy_group(schema_registry(), "Group", max_dummy_id(root) + 1)
        return build_part(context, element, parent, parent, "Groups", at_cursor=False)


_BOX_TYPES = tuple((spec, spec.removeprefix("IFO_"), "") for spec in InfoBoxMapper.spec_names)
_POLYGON_TYPES = tuple((spec, spec.removeprefix("IFO_"), "") for spec in POLYGON_SPECS)


class ANNO_OT_add_ifo_box(_AddOperator):
    bl_idname = "anno.add_ifo_box"
    bl_label = "Add Info Box"
    bl_description = "Add a bounding / intersect / hit box to the Info group"
    created_label = "info box"

    box_type: EnumProperty(name="Type", items=_BOX_TYPES, default="IFO_BoundingBox")

    def add(self, context: bpy.types.Context, root: bpy.types.Object) -> bpy.types.Object:
        registry = schema_registry()
        group = ensure_group(context, root, kinds.INFO_GROUP)
        return build_part(context, new_ifo_box(registry, self.box_type), group, group, registry.spec(self.box_type).tag)


class ANNO_OT_add_ifo_polygon(_AddOperator):
    bl_idname = "anno.add_ifo_polygon"
    bl_label = "Add Info Polygon"
    bl_description = "Add a blocker / quay polygon to the Info group"
    created_label = "info polygon"

    polygon_type: EnumProperty(name="Type", items=_POLYGON_TYPES, default="IFO_BuildBlocker")

    def add(self, context: bpy.types.Context, root: bpy.types.Object) -> bpy.types.Object:
        registry = schema_registry()
        group = ensure_group(context, root, kinds.INFO_GROUP)
        element = new_ifo_polygon(registry, self.polygon_type)
        return build_part(context, element, group, group, registry.spec(self.polygon_type).tag, at_cursor=False)


MENU_ITEMS = (
    MenuItem("ADD", "anno.add_file", "Sub-File...", "FILE", 20),
    MenuItem("ADD", "anno.add_decal", "Decal", "IMAGE_PLANE", 30),
    MenuItem("ADD", "anno.add_light", "Light", "LIGHT", 40),
    MenuItem("ADD", "anno.add_particle", "Particle", "PARTICLES", 50),
    MenuItem("ADD", "anno.add_dummy_group", "Dummy Group", "OUTLINER_COLLECTION", 60),
    MenuItem("ADD", "anno.add_dummy", "Dummy", "EMPTY_ARROWS", 70),
    MenuItem("ADD", "anno.add_ifo_box", "Info Box", "CUBE", 80),
    MenuItem("ADD", "anno.add_ifo_polygon", "Info Polygon", "MESH_PLANE", 90),
)
BPY_CLASSES = (
    ANNO_OT_add_file,
    ANNO_OT_add_decal,
    ANNO_OT_add_light,
    ANNO_OT_add_particle,
    ANNO_OT_add_dummy,
    ANNO_OT_add_dummy_group,
    ANNO_OT_add_ifo_box,
    ANNO_OT_add_ifo_polygon,
)
REGISTER_PRIORITY = 30
