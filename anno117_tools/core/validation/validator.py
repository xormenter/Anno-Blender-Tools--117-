"""Runs all discovered rules over a validation target."""

from __future__ import annotations

import importlib
import logging
import pkgutil
from collections.abc import Iterable, Sequence

from .issue import Issue, Severity
from .rule import Rule
from .validation_target import ValidationTarget

log = logging.getLogger(__name__)


class Validator:
    """Holds rules and runs them, isolating crashing rules."""

    def __init__(self, rules: Sequence[Rule]) -> None:
        self._rules: tuple[Rule, ...] = tuple(rules)

    @property
    def rules(self) -> tuple[Rule, ...]:
        """The rules in run order."""
        return self._rules

    @staticmethod
    def discover() -> Validator:
        """Collect ``RULES`` from every module of ``core.validation.rules``."""
        from . import rules as rules_package

        collected: list[Rule] = []
        for info in sorted(pkgutil.iter_modules(rules_package.__path__), key=lambda i: i.name):
            module = importlib.import_module(f"{rules_package.__name__}.{info.name}")
            collected.extend(getattr(module, "RULES", ()))
        return Validator(collected)

    def run(self, target: ValidationTarget) -> list[Issue]:
        """Run every rule; sorted by severity (errors first), then code."""
        issues: list[Issue] = []
        for rule in self._rules:
            try:
                issues.extend(rule.check(target))
            except Exception as exc:
                log.exception("validation rule %s crashed on %s", rule.code_prefix, target.asset.data_path)
                issues.append(
                    Issue(
                        Severity.ERROR,
                        "validation.rule_crashed",
                        f"Validation rule '{rule.code_prefix}' crashed: {exc}",
                        path=str(target.asset.data_path),
                    )
                )
        issues.sort(key=lambda i: (-int(i.severity), i.code))
        return issues

    @staticmethod
    def has_errors(issues: Iterable[Issue]) -> bool:
        """True when any issue has ERROR severity."""
        return any(issue.severity == Severity.ERROR for issue in issues)
