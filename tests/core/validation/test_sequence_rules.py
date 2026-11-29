from __future__ import annotations

from anno117_tools.core.domain.element import Element
from anno117_tools.core.validation.issue import Issue, Severity
from anno117_tools.core.validation.rules.sequences import RULES

from .helpers import el, fv, ref, target


def _track_el(uid: str, **fields: object) -> Element:
    return el("SEQUENCE_Track_TrackElement", uid, tuple(fv(k, v) for k, v in fields.items()))


def _seq(uid: str, sid: int, *elements: Element) -> Element:
    track = el("SEQUENCE_Track", uid + "t", TrackElement=elements)
    return el("SEQUENCE", uid, (fv("SequenceID", sid),), Track=(track,))


def _run(main: Element) -> list[Issue]:
    return [i for rule in RULES for i in rule.check(target(main))]


def _models() -> tuple[Element, ...]:
    anims = (el("ANIMATION", "a0"), el("ANIMATION", "a1"))
    return (el("MODEL", "m0", Animations=anims), el("MODEL", "m1"))


def _anim(model: object, animation: int) -> Element:
    return _track_el("e", Type=0, StartTime=0, EndTime=10, ModelID=model, AnimationID=animation)


def _codes(issues: list[Issue]) -> list[str]:
    return [i.code for i in issues]


def test_good_animation() -> None:
    main = el("MAIN", "m", Models=_models(), Sequences=(_seq("s", 1, _anim(ref(unresolved_index=0), 1)),))
    assert _run(main) == []
    main = el("MAIN", "m", Models=_models(), Sequences=(_seq("s", 1, _anim(ref(target_uid="m0"), 0)),))
    assert _run(main) == []


def test_bad_animation_id_and_model() -> None:
    for model, animation in ((ref(unresolved_index=0), 2), (ref(unresolved_index=9), 0), (ref(), 0)):
        main = el("MAIN", "m", Models=_models(), Sequences=(_seq("s", 7, _anim(model, animation)),))
        issues = _run(main)
        assert _codes(issues) == ["seq.bad_animation_ref"]
        assert issues[0].severity == Severity.ERROR and "Sequence 7" in issues[0].message


def test_duplicate_id() -> None:
    main = el("MAIN", "m", Sequences=(_seq("a", 5), _seq("b", 5), _seq("c", 6)))
    issues = _run(main)
    assert _codes(issues) == ["seq.duplicate_id"] and issues[0].severity == Severity.WARNING
    assert issues[0].element_uid == "b"


def _state(cond: int) -> Element:
    return _track_el("st", Type=2, StartTime=0, EndTime=10, Condition=cond)


def test_never_set_and_unused() -> None:
    xf = el("TRANSFORMER", "x", (fv("Conditions", 32 | 64),))  # Common01 + Common02
    main = el("MAIN", "m", Transformer=(xf,), Sequences=(_seq("s", 1, _state(32)),))
    assert _run(main) == [i for i in _run(main) if i.code == "cond.never_set"]
    issue = _run(main)[0]
    assert issue.severity == Severity.WARNING and "Common02" in issue.message
    main = el("MAIN", "m", Transformer=(xf,), Sequences=(_seq("s", 1, _state(32 | 128)),))
    issues = _run(main)
    assert sorted(_codes(issues)) == ["cond.never_set", "cond.set_unused"]
    unused = next(i for i in issues if i.code == "cond.set_unused")
    assert unused.severity == Severity.INFO and "Common03" in unused.message


def test_no_state_means_no_condition_issues() -> None:
    xf = el("TRANSFORMER", "x", (fv("Conditions", 32),))
    assert _run(el("MAIN", "m", Transformer=(xf,), Sequences=(_seq("s", 1),))) == []
    assert _run(el("MAIN", "m")) == []
