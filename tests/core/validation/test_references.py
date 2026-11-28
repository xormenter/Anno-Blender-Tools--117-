from __future__ import annotations

from anno117_tools.core.domain.element import ElementRef
from anno117_tools.core.validation.issue import Severity
from anno117_tools.core.validation.rules.references import RULES

from .helpers import el, fv, target


def _issues(r: ElementRef) -> list[tuple[Severity, str]]:
    main = el("MAIN", "m", Models=(el("BONELINK", "b", (fv("ModelID", r),)),))
    return [(i.severity, i.code) for i in RULES[0].check(target(main))]


def test_broken() -> None:
    assert _issues(ElementRef()) == [(Severity.ERROR, "ref.broken")]


def test_dangling() -> None:
    assert _issues(ElementRef(unresolved_index=5)) == [(Severity.WARNING, "ref.dangling")]
    assert _issues(ElementRef(unresolved_name="x")) == [(Severity.WARNING, "ref.dangling")]


def test_resolved_ok() -> None:
    assert _issues(ElementRef(target_uid="x")) == []
