"""Schema-correct defaults of new feedback sub-elements: configs, loops, steps and branch arms (16 §1.2, §8.3)."""

from __future__ import annotations

import struct

from ..infra.text_escape import escape
from ..schema.field_spec import FieldKind
from ..sequences.new_sub import NewSub

DEFINITION = "FC_FeedbackDefinition"
CONFIG = "FC_FeedbackConfig"
ASSET_VARIATION_LIST = "FC_AssetVariationList"
SEQUENCE_DEFINITION = "FC_SequenceDefinition"
LOOP = "FC_Loop"
DEFAULT_STATE = "FC_DefaultState"
CONTAINER = "FC_ElementContainer"
STEP = "FC_Step"
BRANCH_ITEM = "FC_BranchItem"
BRANCH_PAIR = "FC_BranchPair"
MAX_LOOPS = 3
BRANCH = 3
STEP_KINDS: tuple[int, ...] = (0, 1, 2, 3, 4, 6, 7, 9, 10, 11, 12)

_I, _B, _F, _S, _X = FieldKind.INT, FieldKind.BOOL, FieldKind.FLOAT, FieldKind.STRING, FieldKind.BINARY
_N = FieldKind.NAME_REF  # dummy / dummy group by name; written unset, the editor sets the target
_Field = tuple[str, FieldKind, object]
_EMPTY_BLOB = escape(struct.pack("<i", 0))  # a length-prefixed list without entries

_STEP_FIELDS: dict[int, tuple[_Field, ...]] = {
    0: (
        ("WalkSequence", _I, 0),
        ("StartDummyId", _I, 0),
        ("TargetDummyId", _I, 0),
        ("StartDummy", _N, None),
        ("TargetDummy", _N, None),
        ("SpeedFactorF", _F, 1.0),
        ("WalkFromCurrentPosition", _B, 0),
        ("UseTargetDummyDirection", _B, 0),
    ),
    1: (
        ("m_IdleSequenceID", _I, 0),
        ("MinPlayCount", _I, 1),
        ("MaxPlayCount", _I, 1),
        ("MinPlayTime", _I, 0),
        ("MaxPlayTime", _I, 0),
        ("ResetStartTime", _B, 0),
    ),
    2: (("MinTime", _I, 1000), ("MaxTime", _I, 1000)),
    3: (),
    4: (
        ("SplineName", _S, ""),
        ("MoveToSplineStart", _B, 0),
        ("FollowBackwards", _B, 0),
        ("SpeedFactorF", _F, 1.0),
        ("WalkSequence", _I, 0),
        ("StartDummyId", _I, 0),
        ("TargetDummyId", _I, 0),
    ),
    6: (("ShowObject", _B, 1), ("FadingMode", _I, 0), ("TimeOffset", _I, 0)),
    7: (("BarrierId", _I, 0), ("TimeOffset", _I, 0)),
    9: (("m_MinScaleFactor", _F, 1.0), ("m_MaxScaleFactor", _F, 1.0)),
    10: (
        ("TurnToDummy", _N, None),
        ("TurnToDummyId", _I, 0),
        ("TurnAngleF", _F, 0.0),
        ("TurnSequence", _I, 0),
    ),
    11: (
        ("CenterDummy", _N, None),
        ("CenterDummyId", _I, 0),
        ("RandomRadiusF", _F, 5.0),
        ("TargetDirectionF", _F, 0.0),
        ("UseTargetDirection", _B, 0),
        ("WalkSequence", _I, 0),
        ("SpeedFactor", _F, 1.0),
    ),
    12: (
        ("m_SequenceIds", _X, _EMPTY_BLOB),
        ("SequenceEventID", _I, 0),
        ("MinPlayCount", _I, 1),
        ("MaxPlayCount", _I, 1),
        ("MinPlayTime", _I, 0),
        ("MaxPlayTime", _I, 0),
    ),
}


def _keys(fields: tuple[_Field, ...]) -> list[str]:
    return [f[0] for f in fields]


def new_feedback_definition() -> NewSub:
    """The FeedbackDefinition holding all configs (only needed for a group imported without one)."""
    fields: tuple[_Field, ...] = (("ValidSequenceIDs", _X, _EMPTY_BLOB),)
    return NewSub(DEFINITION, "FeedbackDefinition", fields, "FeedbackConfigs|ValidSequenceIDs")


def new_config() -> NewSub:
    """A FeedbackConfig; its AssetVariationList and SequenceDefinition are separate subs below it."""
    head: tuple[_Field, ...] = (("hasValue", _B, 1), ("MainObject", _I, 0))
    tail: tuple[_Field, ...] = (
        ("IgnoreRootObjectXZRotation", _B, 0),
        ("IsAlwaysVisibleActor", _B, 0),
        ("ApplyScaleToMovementSpeed", _B, 0),
        ("ActorCount", _I, 1),
        ("MaxActorCount", _I, 1),
        ("CreateChance", _I, 100),
        ("BoneLink", _S, ""),
        ("RenderFlags", _I, 0),
        ("MultiplyActorByDummyCount", _N, None),
    )
    order = ["hasValue", "AssetVariationList", "MainObject", "SequenceDefinitions", *_keys(tail)]
    return NewSub(CONFIG, "FeedbackConfigs", head + tail, "|".join(order))


def new_asset_variation_list() -> NewSub:
    """An empty GUID list of a config."""
    fields: tuple[_Field, ...] = (("GuidVariationList", _X, _EMPTY_BLOB),)
    return NewSub(ASSET_VARIATION_LIST, "AssetVariationList", fields, "AssetVariations|GuidVariationList")


def new_sequence_definition() -> NewSub:
    """The SequenceDefinition holding the loops of a config."""
    fields: tuple[_Field, ...] = (("hasValue", _B, 1),)
    return NewSub(SEQUENCE_DEFINITION, "SequenceDefinitions", fields, "hasValue|Loop0|Loop1|Loop2")


def new_loop(number: int) -> NewSub:
    """Loop ``number`` (0..2) of a SequenceDefinition; DefaultState and container are separate subs below it."""
    if not 0 <= number < MAX_LOOPS:
        raise ValueError(f"loop number {number} out of range")
    fields: tuple[_Field, ...] = (("hasValue", _B, 1),)
    return NewSub(LOOP, f"Loop{number}", fields, "hasValue|DefaultState|ElementContainer")


def new_default_state() -> NewSub:
    """The default actor state at the start of a loop."""
    fields: tuple[_Field, ...] = (
        ("DummyName", _N, None),
        ("DummyId", _I, 0),
        ("SequenceID", _I, 0),
        ("ForceSequenceRestart", _B, 0),
        ("Visible", _B, 1),
        ("FadeVisibility", _B, 0),
        ("ResetToDefaultEveryLoop", _B, 1),
        ("StartDummyGroup", _N, None),
    )
    return NewSub(DEFAULT_STATE, "DefaultState", fields, "|".join(_keys(fields)))


def new_container() -> NewSub:
    """The step list of a loop."""
    return NewSub(CONTAINER, "ElementContainer", (), "Elements")


def new_step(kind: int) -> NewSub:
    """A step of type ``kind`` with the fields of that type; a Branch gets its arms as separate subs."""
    if kind not in _STEP_FIELDS:
        raise ValueError(f"unknown step type {kind}")
    fields: tuple[_Field, ...] = (("hasValue", _B, 1), ("elementType", _I, kind), *_STEP_FIELDS[kind])
    order = _keys(fields)
    if kind == BRANCH:
        order.append("BranchList")
    return NewSub(STEP, "Elements", fields, "|".join(order))


def new_branch_item(percent: int) -> NewSub:
    """One arm of a Branch; ``percent`` is the stored (cumulative) value."""
    fields: tuple[_Field, ...] = (("pair1", _I, percent),)
    return NewSub(BRANCH_ITEM, "BranchList", fields, "pair1|pair2")


def new_branch_pair() -> NewSub:
    """The step list inside a branch arm."""
    fields: tuple[_Field, ...] = (("hasValue", _B, 1),)
    return NewSub(BRANCH_PAIR, "pair2", fields, "hasValue|Elements")
