from __future__ import annotations

from collections.abc import Iterable

from anno117_tools.core.validation.issue import Issue, Severity
from anno117_tools.core.validation.validation_target import ValidationTarget
from anno117_tools.core.validation.validator import Validator

from .helpers import target


class _Fixed:
    code_prefix = "x"

    def __init__(self, *issues: Issue) -> None:
        self._issues = issues

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        return self._issues


class _Crash:
    code_prefix = "crash"

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        raise RuntimeError("boom")


def test_discover_finds_all() -> None:
    prefixes = {r.code_prefix for r in Validator.discover().rules}
    assert {"ref", "export", "ifo", "structure"} <= prefixes


def test_sorting_and_crash() -> None:
    v = Validator(
        [
            _Fixed(Issue(Severity.INFO, "b", "m"), Issue(Severity.ERROR, "z", "m")),
            _Crash(),
            _Fixed(Issue(Severity.ERROR, "a", "m")),
        ]
    )
    issues = v.run(target())
    assert [i.code for i in issues] == ["a", "validation.rule_crashed", "z", "b"]
    assert Validator.has_errors(issues)
    assert not Validator.has_errors([Issue(Severity.WARNING, "w", "m")])
