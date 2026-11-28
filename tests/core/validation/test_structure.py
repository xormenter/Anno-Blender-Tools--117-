from __future__ import annotations

from anno117_tools.core.validation.rules.structure import RULES

from .helpers import el, target


def test_empty_and_raw() -> None:
    main = el("MAIN", "m", Models=(el("RAW", "r"),))
    assert [i.code for i in RULES[0].check(target(main))] == ["structure.raw_elements"]
    assert [i.code for i in RULES[0].check(target(el("MAIN", "m")))] == ["structure.empty_main"]
