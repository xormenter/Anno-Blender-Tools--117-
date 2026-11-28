"""Classifier for .fc feedback files (07 §1/§6, R3 §3, decisions I3/I5).

Element names follow the task: FC_DummyRoot, FC_DummyGroup, FC_Dummy, FC_FeedbackDefinition,
FC_FeedbackConfig, FC_SequenceDefinition, FC_Loop (Loop0/1/2), FC_DefaultState, FC_Step, FC_BranchItem ...
"""

from __future__ import annotations

from anno117_tools.core.tagtree.tag_node import TagNode

from .ifo_classifier import IfoClassifier

_NAMES: dict[str, str] = {
    "DummyRoot": "FC_DummyRoot",
    "Groups": "FC_DummyGroup",
    "Dummies": "FC_Dummy",
    "FeedbackDefinition": "FC_FeedbackDefinition",
    "FeedbackConfigs": "FC_FeedbackConfig",
    "AssetVariationList": "FC_AssetVariationList",
    "SequenceDefinitions": "FC_SequenceDefinition",
    "Loop0": "FC_Loop",
    "Loop1": "FC_Loop",
    "Loop2": "FC_Loop",
    "DefaultState": "FC_DefaultState",
    "ElementContainer": "FC_ElementContainer",
    "Elements": "FC_Step",
    "BranchList": "FC_BranchItem",
    "pair2": "FC_BranchPair",
}
_RAW: frozenset[tuple[str, str]] = frozenset(
    {("FC_FILE", "SplineData"), ("FC_FILE", "ActorNames"), ("FC_FeedbackConfig", "FeedbackLoops")}
)
_INT_KEYS: frozenset[str] = frozenset(
    {
        "Id",
        "AssetGroupId",
        "IdCounter",
        "elementType",
        "HeightAdaptationMode",
        "Flags",
        "RenderFlags",
        "MainObject",
        "ActorCount",
        "MaxActorCount",
        "CreateChance",
        "MinPlayCount",
        "MaxPlayCount",
        "MinPlayTime",
        "MaxPlayTime",
        "MinTime",
        "MaxTime",
        "FadingMode",
        "TimeOffset",
        "BarrierId",
        "SequenceEventID",
        "pair1",
        "SequenceID",
        "m_IdleSequenceID",
        "WalkSequence",
        "TurnSequence",
    }
)
_FLOAT_KEYS: frozenset[str] = frozenset(
    {
        "x",
        "y",
        "z",
        "w",
        "RotationY",
        "SpeedFactorF",
        "SpeedFactor",
        "TurnAngleF",
        "RandomRadiusF",
        "TargetDirectionF",
        "m_MinScaleFactor",
        "m_MaxScaleFactor",
    }
)


class FcClassifier(IfoClassifier):
    """Same structural rules as ifo; own names, raw sections and kind overrides."""

    file_type: str = "FC"
    root_name: str = "FC_FILE"

    def spec_name(self, parent: str, tag: str) -> str:
        """Spec name of the structure ``tag`` inside ``parent`` (table, else ``<parent>_<tag>``)."""
        return _NAMES.get(tag) or f"{parent}_{tag}"

    def container_item_spec(self, parent: str, container: str, node: TagNode) -> str | None:
        """Spec of an ``<i>`` item; plain text items (ActorNames) are not elements."""
        if (parent, container) in _RAW:
            return None
        return super().container_item_spec(parent, container, node)

    def keep_raw(self, parent: str, tag: str) -> bool:
        """SplineData (M11), ActorNames and the k/v FeedbackLoops stay raw in v1."""
        return (parent, tag) in _RAW or super().keep_raw(parent, tag)

    def kind_override(self, parent: str, key: str) -> str | None:
        """INT for ids, flags and counts (0/1 samples must not turn into BOOL), FLOAT for the factors."""
        if key in _INT_KEYS:
            return "INT"
        if key in _FLOAT_KEYS:
            return "FLOAT"
        return None

    def keep_order(self, spec: str) -> bool:
        """fc element order is fixed per element."""
        return False
