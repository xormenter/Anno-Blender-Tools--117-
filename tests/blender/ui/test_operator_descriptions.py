"""Every registered operator has a tooltip."""

from __future__ import annotations

import bpy

from anno117_tools.registration.class_registry import discover_modules


def test_every_operator_has_a_description() -> None:
    missing = []
    count = 0
    for module in discover_modules():
        for cls in getattr(module, "BPY_CLASSES", ()):
            if not issubclass(cls, bpy.types.Operator):
                continue
            count += 1
            namespace, name = cls.bl_idname.split(".")
            text = getattr(getattr(bpy.ops, namespace), name).get_rna_type().description
            if text in ("", "(undocumented operator)"):
                missing.append(cls.__name__)
    assert count > 50
    assert not missing
