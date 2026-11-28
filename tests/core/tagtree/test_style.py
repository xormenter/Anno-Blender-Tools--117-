from __future__ import annotations

import os
import random
from pathlib import Path

import pytest

from anno117_tools.core.tagtree.tag_node import TagNode
from anno117_tools.core.tagtree.tag_reader import read_tree
from anno117_tools.core.tagtree.tag_style import TagStyle, apply_style
from anno117_tools.core.tagtree.tag_writer import write_tree


def sample(empty_name: str = "i") -> TagNode:
    root = TagNode(name="")
    top = TagNode(name="Config", tail=b"?", head=b"??", short=True)
    top.children = [
        TagNode(name="ConfigType", text="MODEL", tail=b""),
        TagNode(name="Models", children=[TagNode(name="Config", children=[TagNode(name="Name", text="a")])]),
        TagNode(name="Empty"),
        TagNode(name=empty_name, empty=True),
    ]
    root.children = [top]
    return root


def test_cfg_style() -> None:
    root = sample("Foo")
    apply_style(root, TagStyle.CFG)
    assert write_tree(root) == (
        b"<Config><ConfigType>MODEL</ConfigType>\r\n"
        b"<Models><Config><Name>a</Name>\r\n</Config>\r\n</Models>\r\n"
        b"<Empty></Empty>\r\n<Foo></Foo>\r\n</Config>\r\n"
    )


def test_fc_style_equals_cfg_style() -> None:
    a, b = sample(), sample()
    apply_style(a, TagStyle.CFG)
    apply_style(b, TagStyle.FC)
    assert write_tree(a) == write_tree(b)


def test_ifo_style() -> None:
    root = sample()
    apply_style(root, TagStyle.IFO)
    assert write_tree(root) == (
        b"<Config>\r\n"
        b"  <ConfigType>MODEL</ConfigType>\r\n"
        b"  <Models>\r\n"
        b"    <Config>\r\n"
        b"      <Name>a</Name>\r\n"
        b"    </Config>\r\n"
        b"  </Models>\r\n"
        b"  <Empty></Empty>\r\n"
        b"  <i />\r\n"
        b"</Config>"
    )


def test_ifo_empty_node_name_is_normalised() -> None:
    root = TagNode(name="", children=[TagNode(name="Foo", empty=True)])
    apply_style(root, TagStyle.IFO)
    assert root.children[0].name == "Foo "
    assert write_tree(root) == b"<Foo />"


def test_ifo_never_writes_generic_close() -> None:
    root = read_tree(b"<Info>\r\n<A>1</>\r\n</>")
    apply_style(root, TagStyle.IFO)
    assert b"</>" not in write_tree(root)


def test_style_keeps_verbatim_nodes() -> None:
    root = TagNode(name="", children=[TagNode(name="A", text="1"), TagNode(name="R", verbatim=b"<R>x</R>")])
    apply_style(root, TagStyle.CFG)
    assert write_tree(root) == b"<A>1</A>\r\n<R>x</R>"


def test_styled_cfg_reads_back_the_same() -> None:
    root = sample()
    apply_style(root, TagStyle.CFG)
    data = write_tree(root)
    again = read_tree(data)
    apply_style(again, TagStyle.CFG)
    assert write_tree(again) == data


def test_styled_ifo_round_trips() -> None:
    root = sample()
    apply_style(root, TagStyle.IFO)
    data = write_tree(root)
    assert write_tree(read_tree(data)) == data


def reset(root: TagNode) -> None:
    for node in root.iter():
        node.head = b""
        node.tail = b"\r\n"
        node.trail = b""


@pytest.mark.corpus
@pytest.mark.parametrize(("ext", "style"), [("cfg", TagStyle.CFG), ("fc", TagStyle.FC)])
def test_corpus_style_reproduces_vanilla(ext: str, style: TagStyle) -> None:
    files = sorted(Path(os.environ["ANNO117_GAME_DIR"]).rglob(f"*.{ext}"))
    sample_files = random.Random(11).sample(files, min(200, len(files)))
    same = 0
    for path in sample_files:
        data = path.read_bytes()
        tree = read_tree(data)
        reset(tree)
        apply_style(tree, style)
        same += write_tree(tree) == data
    assert same >= 0.99 * len(sample_files)
