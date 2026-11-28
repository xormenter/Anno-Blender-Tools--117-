"""Elements created from scratch (R5 G26/G27 defaults)."""

from __future__ import annotations

import numpy as np

from ...core.domain.element import Element, FieldValue
from ...core.domain.transform import Transform
from ...core.domain.uid import new_uid
from ...core.schema.schema_registry import SchemaRegistry

_ZERO3 = (0.0, 0.0, 0.0)


def _f32(value: float) -> float:
    return float(np.float32(value))


def _vec(values: tuple[float, ...]) -> tuple[float, ...]:
    return tuple(_f32(v) for v in values)


def new_main_element(registry: SchemaRegistry) -> Element:
    """A fresh MAIN element with the defaults of the old addon (G26); entries missing in the schema are left out."""
    spec = registry.spec("MAIN")
    known = {f.key for f in spec.fields}
    wanted = (
        FieldValue("ConfigType", "MAIN"),
        FieldValue("RenderPropertyFlags", 134349184),
        FieldValue("Radius", 0.0),
        FieldValue("Mass", 1.0),
        FieldValue("Drag", 1.0),
        FieldValue("MeshRadius", 0.0),
        FieldValue("Center", _ZERO3),
        FieldValue("Extent", _ZERO3),
        FieldValue("MeshCenter", _ZERO3),
        FieldValue("MeshExtent", _ZERO3),
    )
    return Element(spec="MAIN", uid=new_uid(), fields=tuple(f for f in wanted if f.key in known))


def new_orientation(registry: SchemaRegistry, transform: Transform) -> Element:
    """A fresh ORIENTATION_TRANSFORM (Conditions 0) holding ``transform`` (G27)."""
    registry.spec("ORIENTATION_TRANSFORM")
    return Element(
        spec="ORIENTATION_TRANSFORM",
        uid=new_uid(),
        fields=(
            FieldValue("ConfigType", "ORIENTATION_TRANSFORM"),
            FieldValue("Conditions", 0),
            FieldValue("Position", _vec(transform.position)),
            FieldValue("Rotation", _vec(transform.rotation)),
            FieldValue("Scale", _f32(transform.scale)),
            FieldValue("NonUniformScale", _vec(transform.non_uniform_scale)),
        ),
    )
