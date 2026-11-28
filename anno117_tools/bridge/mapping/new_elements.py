"""Elements created from scratch (R5 G26/G27 defaults)."""

from __future__ import annotations

import numpy as np

from ...core.domain.element import ChildList, Element, FieldValue, Value
from ...core.domain.transform import Transform
from ...core.domain.uid import new_uid
from ...core.schema.field_spec import FieldKind, FieldSpec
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


_NO_DEFAULT_KINDS = frozenset({FieldKind.REF, FieldKind.NAME_REF, FieldKind.BINARY, FieldKind.HEADING})
_POLYGON_SIDE = 2.0


def default_value(field: FieldSpec) -> Value:
    """The schema default of ``field``, else a neutral value of its kind (None for kinds without one)."""
    if field.default is not None:
        return field.default
    kind = field.kind
    if kind in (FieldKind.INT, FieldKind.BOOL):
        return 0
    if kind is FieldKind.FLOAT:
        return 0.0
    if kind in (FieldKind.STRING, FieldKind.PATH):
        return ""
    if kind is FieldKind.VECTOR:
        return (0.0,) * max(len(field.components), 1)
    return None


def has_default(field: FieldSpec) -> bool:
    """True when ``default_value(field)`` can be stored for ``field`` (it is not a reference or binary)."""
    return field.kind not in _NO_DEFAULT_KINDS


def new_part(
    registry: SchemaRegistry,
    spec_name: str,
    name: str | None = None,
    overrides: tuple[FieldValue, ...] = (),
    with_transformer: bool = True,
) -> Element:
    """A fresh element of ``spec_name`` (G24-G27): every required field with its default, then ``overrides``.

    Config specs get their ``ConfigType``; ``name`` fills ``Name`` when the spec has it; specs with a
    ``Transformer`` list get one identity ORIENTATION_TRANSFORM.
    """
    spec = registry.spec(spec_name)
    values: dict[str, Value] = {}
    for field in spec.fields:
        if field.key == "ConfigType" and spec.config_type is not None:
            values[field.key] = spec.config_type
        elif not field.optional and has_default(field):
            values[field.key] = default_value(field)
    if name is not None and spec.field("Name") is not None:
        values["Name"] = name
    for override in overrides:
        values[override.key] = override.value
    fields = tuple(FieldValue(key, value) for key, value in values.items())
    lists: tuple[ChildList, ...] = ()
    if with_transformer and spec.list("Transformer") is not None:
        lists = (ChildList("Transformer", (new_orientation(registry, Transform()),)),)
    order = (*values, *(lst.key for lst in lists))
    return Element(spec=spec_name, uid=new_uid(), fields=fields, lists=lists, order=order)


def new_model(registry: SchemaRegistry, name: str) -> Element:
    """A MODEL without rdm yet (``FileName`` empty: export derives the path)."""
    return new_part(registry, "MODEL", name)


def new_decal(registry: SchemaRegistry, name: str = "Decal") -> Element:
    """A DECAL with unit extents and Type "Terrain" (vanilla: never empty)."""
    return new_part(registry, "DECAL", name, (FieldValue("Extents", (1.0, 1.0, 1.0)), FieldValue("Type", "Terrain")))


def new_light(registry: SchemaRegistry, name: str = "Light") -> Element:
    """A point LIGHT (Type 0) with white diffuse and range 5."""
    return new_part(
        registry,
        "LIGHT",
        name,
        (FieldValue("Type", 0), FieldValue("Diffuse", (1.0, 1.0, 1.0, 1.0)), FieldValue("Range", 5.0)),
    )


def new_particle(registry: SchemaRegistry, name: str = "Particle") -> Element:
    """A PARTICLE without effect file."""
    return new_part(registry, "PARTICLE", name)


def new_file(registry: SchemaRegistry, file_name: str, name: str | None = None) -> Element:
    """A FILE part referencing the sub-file ``file_name``."""
    return new_part(registry, "FILE", name, (FieldValue("FileName", file_name),))


def new_dummy(registry: SchemaRegistry, name: str = "Dummy", dummy_id: int = 0) -> Element:
    """A feedback dummy at the origin with the given ``Id``."""
    return new_part(
        registry,
        "FC_Dummy",
        name,
        (
            FieldValue("hasValue", 1),
            FieldValue("Position", (0.0, 0.0, 0.0)),
            FieldValue("Orientation", (1.0, 0.0, 0.0, 0.0)),
            FieldValue("RotationY", 0.0),
            FieldValue("Id", dummy_id),
        ),
        with_transformer=False,
    )


def new_dummy_group(registry: SchemaRegistry, name: str = "Group", group_id: int = 0) -> Element:
    """An empty feedback dummy group with the given ``Id``."""
    return new_part(
        registry, "FC_DummyGroup", name, (FieldValue("hasValue", 1), FieldValue("Id", group_id)), with_transformer=False
    )


def new_ifo_box(registry: SchemaRegistry, spec_name: str = "IFO_BoundingBox", name: str | None = None) -> Element:
    """An info box (unit half extents, identity rotation)."""
    return new_part(
        registry,
        spec_name,
        name,
        (
            FieldValue("Position", (0.0, 0.0, 0.0)),
            FieldValue("Rotation", (0.0, 0.0, 0.0, 1.0)),
            FieldValue("Extents", (1.0, 1.0, 1.0)),
        ),
        with_transformer=False,
    )


def new_ifo_polygon(registry: SchemaRegistry, spec_name: str = "IFO_BuildBlocker") -> Element:
    """An info polygon: a square of side 2 around the origin (``xf``/``zf`` points)."""
    spec = registry.spec(spec_name)
    point_spec = f"{spec_name}_Position"
    half = _POLYGON_SIDE / 2.0
    points = tuple(
        Element(
            spec=point_spec,
            uid=new_uid(),
            fields=(FieldValue("xf", _f32(x)), FieldValue("zf", _f32(z))),
            order=("xf", "zf"),
        )
        for x, z in ((-half, -half), (half, -half), (half, half), (-half, half))
    )
    return Element(
        spec=spec.name,
        uid=new_uid(),
        lists=(ChildList("Position", points),),
        order=("Position",),
    )
