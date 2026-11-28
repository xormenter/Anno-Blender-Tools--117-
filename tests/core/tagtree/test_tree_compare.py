import pytest

from anno117_tools.core.tagtree.tag_node import TagNode
from anno117_tools.core.tagtree.tree_compare import (
    CompareLevel,
    compare_bytes,
    compare_trees,
)


def leaf(name: str, text: str, **kw: object) -> TagNode:
    return TagNode(name=name, text=text, **kw)  # type: ignore[arg-type]


def root(*children: TagNode) -> TagNode:
    return TagNode(name="Config", children=list(children))


def test_identical() -> None:
    r = compare_trees(root(leaf("A", "1")), root(leaf("A", "1")))
    assert r.level == CompareLevel.IDENTICAL and r.differences == ()


def test_whitespace_equivalent() -> None:
    r = compare_trees(root(leaf("A", "1")), root(leaf("A", "1", trail=b"  ", tail=b"\n")))
    assert r.level == CompareLevel.EQUIVALENT


def test_number_text_equivalent() -> None:
    r = compare_trees(root(leaf("A", "0.5")), root(leaf("A", "0.500000")))
    assert r.level == CompareLevel.EQUIVALENT


def test_other_text_different() -> None:
    r = compare_trees(root(leaf("A", "abc")), root(leaf("A", "abd")))
    assert r.level == CompareLevel.DIFFERENT
    assert r.differences[0].path == "Config/A"


def test_field_order_equivalent() -> None:
    a = root(leaf("A", "1"), leaf("B", "2"))
    b = root(leaf("B", "2"), leaf("A", "1"))
    assert compare_trees(a, b).level == CompareLevel.EQUIVALENT


def test_same_tag_siblings_swapped_different() -> None:
    def cfg(n: str) -> TagNode:
        return TagNode(name="Config", children=[leaf("Name", n)])

    r = compare_trees(root(cfg("x"), cfg("y")), root(cfg("y"), cfg("x")))
    assert r.level == CompareLevel.DIFFERENT
    assert r.differences[0].path == "Config/Config[0]/Name"


def test_unordered_list() -> None:
    def cfg(n: str) -> TagNode:
        return TagNode(name="Config", children=[leaf("Name", n)])

    lst = lambda *c: TagNode(name="Models", children=list(c))  # noqa: E731
    r = compare_trees(lst(cfg("x"), cfg("y")), lst(cfg("y"), cfg("x")), unordered_lists=frozenset({"Models"}))
    assert r.level == CompareLevel.EQUIVALENT


def test_missing_tag() -> None:
    r = compare_trees(root(leaf("A", "1"), leaf("B", "2")), root(leaf("A", "1")))
    assert r.level == CompareLevel.DIFFERENT
    assert r.differences[0].path == "Config/B"


def test_cdata_exact() -> None:
    a = root(TagNode(name="D", data=b"\x01"))
    b = root(TagNode(name="D", data=b"\x02"))
    assert compare_trees(a, b).level == CompareLevel.DIFFERENT


def test_differences_capped() -> None:
    a = root(*[leaf(f"T{i}", "a") for i in range(80)])
    b = root(*[leaf(f"T{i}", "b") for i in range(80)])
    assert len(compare_trees(a, b).differences) == 50


def test_compare_bytes_identical() -> None:
    assert compare_bytes(b"x", b"x").level == CompareLevel.IDENTICAL


def test_compare_bytes_parsed() -> None:
    pytest.importorskip("anno117_tools.core.tagtree.tag_reader")
    r = compare_bytes(b"<Config><A>1</A></Config>\r\n", b"<Config><A>1.0</A></Config>\r\n")
    assert r.level == CompareLevel.EQUIVALENT
