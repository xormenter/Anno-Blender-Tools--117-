from __future__ import annotations

from anno117_tools.core.domain.asset_document import FileType
from anno117_tools.core.schema.field_spec import FieldKind, VectorStyle
from anno117_tools.core.schema.schema_registry import SchemaRegistry

CONFIG_TYPES = [
    "MAIN",
    "FILE",
    "ORIENTATION_TRANSFORM",
    "MODEL",
    "MATERIAL",
    "DECAL",
    "SEQUENCE",
    "CLOTH",
    "PARTICLE",
    "LIGHT",
    "ANIMATION_TRANSFORM",
    "DAYNIGHT_TRANSFORM",
    "DAMAGE_TRANSFORM",
    "VISIBILITY_TRANSFORM",
    "ANIMATION",
    "COLOR_TRANSFORM",
    "OBJECTLINK_TRANSFORM",
    "BONELINK_TRANSFORM",
    "COLLISION",
    "DISTANCESCALE_TRANSFORM",
    "RENDERFLAG_TRANSFORM",
]


def test_registry_is_consistent() -> None:
    assert SchemaRegistry.load_default().validate() == []


def test_all_config_types_present() -> None:
    reg = SchemaRegistry.load_default()
    assert len(CONFIG_TYPES) == 21
    for ct in CONFIG_TYPES:
        assert reg.spec_for_config_type(ct) is not None, ct
    assert reg.root_spec(FileType.CFG).name == "CFG_FILE"


def test_material_keeps_order() -> None:
    assert SchemaRegistry.load_default().spec("MATERIAL").keep_order


def test_orientation_vectors() -> None:
    spec = SchemaRegistry.load_default().spec("ORIENTATION_TRANSFORM")
    pos, rot = spec.field("Position"), spec.field("Rotation")
    assert pos is not None and pos.kind is FieldKind.VECTOR and pos.vector_style is VectorStyle.FLAT
    assert pos.components == ("x", "y", "z")
    assert rot is not None and rot.vector_style is VectorStyle.FLAT and rot.components == ("x", "y", "z", "w")


def test_semicolon_key_exists() -> None:
    reg = SchemaRegistry.load_default()
    assert any(spec.field("DistanceScaleStartDistance;") is not None for spec in reg.specs())


def test_overlay_refs_and_help() -> None:
    reg = SchemaRegistry.load_default()
    model_id = reg.spec("BONELINK_TRANSFORM").field("ModelID")
    assert model_id is not None and model_id.kind is FieldKind.REF and model_id.ref_list == "Models"
    track = reg.spec("SEQUENCE_Track_TrackElement")
    particle = track.field("ParticleID")
    assert particle is not None and particle.ref_list == "Particles"
    name = reg.spec("MODEL").field("Name")
    assert name is not None and name.help
    assert reg.spec("CLOTH").field("CollisionIndex") is None
