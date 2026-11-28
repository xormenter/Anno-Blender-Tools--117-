"""Drag & drop of .cfg and .rdm files into the 3D viewport (R4 section 8)."""

import bpy


class IO_FH_anno_files(bpy.types.FileHandler):
    bl_idname = "IO_FH_anno_files"
    bl_label = "Anno 117 (.cfg, .rdm)"
    bl_import_operator = "anno.import_asset"  # dispatches .rdm files to anno.import_rdm
    bl_file_extensions = ".cfg;.rdm"

    @classmethod
    def poll_drop(cls, context: bpy.types.Context) -> bool:
        return context.area is not None and context.area.type == "VIEW_3D"


BPY_CLASSES = (IO_FH_anno_files,)
REGISTER_PRIORITY = 42
