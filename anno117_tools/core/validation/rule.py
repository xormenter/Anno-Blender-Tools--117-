"""The validation rule protocol."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

from .issue import Issue
from .validation_target import ValidationTarget


class Rule(Protocol):
    """One validation rule. Modules in ``rules/`` expose ``RULES: tuple[Rule, ...]``."""

    code_prefix: str

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        """Yield the issues found in ``target``."""
        ...
