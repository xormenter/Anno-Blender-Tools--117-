from __future__ import annotations

import struct
from dataclasses import replace

from anno117_tools.core.domain.asset_document import AssetDocument, FileType, ModelAsset
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.domain.element import Element, RawFragment
from anno117_tools.core.feedback import spline_data_codec as codec
from anno117_tools.core.feedback.spline import FeedbackSpline
from anno117_tools.core.validation.issue import Issue, Severity
from anno117_tools.core.validation.rules.feedback import RULES as FEEDBACK_RULES
from anno117_tools.core.validation.rules.guids import RULES as GUID_RULES
from anno117_tools.core.validation.rules.guids import decode_guid_variations, element_guids
from anno117_tools.core.validation.validation_target import ValidationTarget
from anno117_tools.core.validation.validator import Validator

from .helpers import el, fv, target


def dummy(name: str, number: int, uid: str | None = None) -> Element:
    return el("FC_Dummy", uid or f"d{name}{number}", (fv("Name", name), fv("Id", number)))


def group(name: str, dummies: tuple[Element, ...], uid: str = "g") -> Element:
    return el("FC_DummyGroup", uid, (fv("Name", name),), Dummies=dummies)


def step(kind: int, uid: str, **fields: object) -> Element:
    return el("FC_Step", uid, (fv("elementType", kind), *(fv(k, v) for k, v in fields.items())))


def config(steps: tuple[Element, ...], uid: str = "c", **fields: object) -> Element:
    container = el("FC_ElementContainer", uid + "ec", Elements=steps)
    loop = el("FC_Loop", uid + "l", ElementContainer=(container,))
    seq = el("FC_SequenceDefinition", uid + "s", Loop0=(loop,))
    return el("FC_FeedbackConfig", uid, tuple(fv(k, v) for k, v in fields.items()), SequenceDefinitions=(seq,))


def fc_target(
    groups: tuple[Element, ...] = (), configs: tuple[Element, ...] = (), known: frozenset[int] | None = None
) -> ValidationTarget:
    root = el(
        "FC_FILE",
        "fc",
        DummyRoot=(el("FC_DummyRoot", "dr", Groups=groups),),
        FeedbackDefinition=(el("FC_FeedbackDefinition", "fd", FeedbackConfigs=configs),),
    )
    base = target(el("MAIN", "m"))
    asset = ModelAsset(DataPath.of("a/b.cfg"), base.asset.graphics, None, AssetDocument(FileType.FC, root))
    return replace(base, asset=asset, known_guids=known)


def codes(t: ValidationTarget) -> list[tuple[Severity, str, str | None]]:
    return [(i.severity, i.code, i.element_uid) for i in FEEDBACK_RULES[0].check(t)]


def blob(*guids: int) -> bytes:
    body = b"".join(struct.pack("<ii", g, -1) for g in guids)
    return struct.pack("<i", len(body)) + body


def test_no_feedback_no_issues() -> None:
    assert list(FEEDBACK_RULES[0].check(target(el("MAIN", "m")))) == []
    assert list(GUID_RULES[0].check(target(el("MAIN", "m")))) == []


def test_duplicate_name_with_fix() -> None:
    t = fc_target((group("g", (dummy("a", 1, "x"), dummy("a", 2, "y"))),))
    issues = [i for i in FEEDBACK_RULES[0].check(t) if i.code == "fc.duplicate_dummy_name"]
    assert [(i.severity, i.element_uid, i.fix_id) for i in issues] == [(Severity.ERROR, "y", "fc.auto_number")]


def test_duplicate_id() -> None:
    t = fc_target((group("g", (dummy("a", 1, "x"), dummy("b", 1, "y"))),))
    assert (Severity.ERROR, "fc.duplicate_dummy_id", "y") in codes(t)


def test_unique_dummies_clean() -> None:
    t = fc_target((group("g", (dummy("a", 1), dummy("b", 2))),), (config((step(2, "s"),)),))
    assert codes(t) == []


def test_group_naming_ok_and_gap() -> None:
    cfg = config((step(2, "s"),), MultiplyActorByDummyCount="w")
    ok = group("w", (dummy("w_1", 2), dummy("w_0", 1)), "gw")
    assert codes(fc_target((ok,), (cfg,))) == []
    gap = group("w", (dummy("w_0", 1), dummy("w_2", 2)), "gw")
    assert (Severity.ERROR, "fc.group_naming", "gw") in codes(fc_target((gap,), (cfg,)))


def test_group_naming_only_for_used_groups() -> None:
    bad = group("w", (dummy("zz", 1),), "gw")
    assert codes(fc_target((bad,), (config((step(2, "s"),)),))) == []


def test_group_naming_start_dummy_group() -> None:
    state = el("FC_DefaultState", "ds", (fv("StartDummyGroup", "w"),))
    loop = el("FC_Loop", "l", DefaultState=(state,))
    seq = el("FC_SequenceDefinition", "sd", Loop0=(loop,))
    cfg = el("FC_FeedbackConfig", "c", SequenceDefinitions=(seq,))
    bad = group("w", (dummy("a", 1),), "gw")
    assert (Severity.ERROR, "fc.group_naming", "gw") in codes(fc_target((bad,), (cfg,)))


def test_empty_config() -> None:
    t = fc_target(configs=(config(()),))
    assert (Severity.WARNING, "fc.empty_config", "c") in codes(t)


def test_walk_same_target() -> None:
    cfg = config((step(0, "w1", TargetDummy="a"), step(0, "w2", TargetDummy="a"), step(0, "w3", TargetDummy="b")))
    found = [c for c in codes(fc_target(configs=(cfg,))) if c[1] == "fc.walk_same_target"]
    assert found == [(Severity.INFO, "fc.walk_same_target", "w2")]


def test_walk_start_equals_target() -> None:
    cfg = config((step(0, "w1", StartDummy="a", TargetDummy="a"),))
    assert (Severity.INFO, "fc.walk_same_target", "w1") in codes(fc_target(configs=(cfg,)))


def test_decode_guid_variations() -> None:
    assert decode_guid_variations(blob(5, 7)) == ((5, -1), (7, -1))
    assert decode_guid_variations(b"") == ()
    assert decode_guid_variations(b"\x01\x02") == ()
    assert decode_guid_variations(struct.pack("<ii", 9, 3)) == ((9, 3),)  # no header


def test_element_guids() -> None:
    owner = el("FC_AssetVariationList", "o", (fv("GuidVariationList", blob(3)),))
    assert element_guids(owner) == (3,)
    assert element_guids(el("FC_AssetVariationList", "o")) == ()


def _guid_target(known: frozenset[int] | None) -> ValidationTarget:
    owner = el("FC_AssetVariationList", "o", (fv("GuidVariationList", blob(10, 11)),))
    cfg = el("FC_FeedbackConfig", "c", AssetVariationList=(owner,))
    return fc_target(configs=(cfg,), known=known)


def test_unknown_guid() -> None:
    issues = list(GUID_RULES[0].check(_guid_target(frozenset({10}))))
    assert [(i.severity, i.code, i.element_uid) for i in issues] == [(Severity.WARNING, "fc.unknown_guid", "o")]


def test_unknown_guid_skipped_without_index() -> None:
    assert list(GUID_RULES[0].check(_guid_target(None))) == []


def test_validator_discovers_rules() -> None:
    issues: list[Issue] = Validator.discover().run(_guid_target(frozenset()))
    assert any(i.code == "fc.unknown_guid" for i in issues)


def _branch(*thresholds: int) -> Element:
    items = tuple(el("FC_BranchItem", f"b{i}", (fv("pair1", t),)) for i, t in enumerate(thresholds))
    return el("FC_Step", "br", (fv("elementType", 3),), BranchList=items)


def _branch_codes(*thresholds: int) -> list[Issue]:
    from anno117_tools.core.validation.rules.feedback_branches import RULES as BRANCH_RULES

    return list(BRANCH_RULES[0].check(fc_target(configs=(config((_branch(*thresholds),)),))))


def test_branch_cumulative_is_fine() -> None:
    assert _branch_codes(50, 100) == []


def test_branch_not_cumulative_warns_with_values() -> None:
    for values in ((50, 50), (60, 40, 100), (30, 60)):
        found = _branch_codes(*values)
        assert [(i.severity, i.code) for i in found] == [(Severity.WARNING, "fc.branch_not_cumulative")]
        assert ", ".join(map(str, values)) in found[0].message


def _spline_target(follow: str, spline_names: tuple[str, ...]) -> ValidationTarget:
    splines = tuple(FeedbackSpline.from_control_points(n, [(0, 0, 0), (1, 0, 0)], 0.25) for n in spline_names)
    node = codec.encode(splines, tuple(False for _ in splines))
    t = fc_target(configs=(config((step(4, "f", SplineName=follow),)),))
    assert t.asset.feedback is not None
    root = replace(t.asset.feedback.root, raw=(RawFragment(node),))
    asset = replace(t.asset, feedback=AssetDocument(FileType.FC, root))
    return replace(t, asset=asset)


def test_unknown_spline_is_error() -> None:
    from anno117_tools.core.validation.rules.feedback_splines import RULES as SPLINE_RULES

    assert list(SPLINE_RULES[0].check(_spline_target("a", ("a",)))) == []
    found = list(SPLINE_RULES[0].check(_spline_target("zzz", ("a",))))
    assert [(i.severity, i.code, i.element_uid) for i in found] == [(Severity.ERROR, "fc.unknown_spline", "f")]
