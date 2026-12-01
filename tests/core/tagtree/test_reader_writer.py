from __future__ import annotations

import os
import random
from pathlib import Path

import pytest

from anno117_tools.core.errors import ReadError
from anno117_tools.core.tagtree.tag_node import TagNode
from anno117_tools.core.tagtree.tag_reader import read_tree
from anno117_tools.core.tagtree.tag_writer import write_tree
from tools.dev_paths import FIXTURES_DIR

FIXTURES = FIXTURES_DIR / "tagtree"


def load(name: str) -> tuple[bytes, TagNode]:
    data = (FIXTURES / name).read_bytes()
    return data, read_tree(data)


def child(node: TagNode, name: str) -> TagNode:
    found = node.find(name)
    assert found is not None
    return found


@pytest.mark.parametrize("path", sorted(FIXTURES.iterdir()), ids=lambda p: p.name)
def test_every_fixture_round_trips(path: Path) -> None:
    data = path.read_bytes()
    assert write_tree(read_tree(data)) == data


def test_bracket_headings() -> None:
    _, root = load("bracket_headings.cfg")
    config = root.children[0]
    heading = config.children[1]
    assert heading.name == "Common [ModelCommon]"
    assert heading.text == "Common [ModelCommon]"
    assert config.children[3].name == "Sheen [PhysicallyBasedSubstance]"


def test_semicolon_names() -> None:
    _, root = load("semicolon_names.cfg")
    assert child(root.children[0], "DistanceScaleStartDistance;").text == "10"
    assert root.children[0].find("DistanceScaleStartDistance") is None


def test_generic_close_sets_short() -> None:
    _, root = load("generic_close.ifo")
    box = root.children[0].children[0]
    assert child(box, "Name").short is True
    assert child(box, "Position").children[0].short is True
    assert box.short is False
    assert root.children[0].tail == b""


def test_self_closing_keeps_trailing_space_in_name() -> None:
    _, root = load("self_closing.ifo")
    heightmap = root.children[0].children[0]
    cells = heightmap.children[0].children
    assert [c.name for c in cells] == ["i ", "i "]
    assert all(c.empty for c in cells)
    foo = heightmap.children[1]
    assert foo.name == "Foo" and foo.empty


def test_control_and_high_bytes_in_values() -> None:
    _, root = load("control_bytes.cfg")
    config = root.children[0]
    assert child(config, "PresetName").text == "\x01\x08\x01"
    assert child(config, "Name").text == "@\xf9;\x86\xfe\x01"
    assert child(config, "Odd").text == "a\x0bb\x0b"


def test_entities_kept_verbatim() -> None:
    _, root = load("entities.cfg")
    assert child(root.children[0], "Name").text == "&lt;Default Material&gt;"


def test_multiple_top_level_nodes_and_empty_text() -> None:
    _, root = load("multi_toplevel.fc")
    assert [c.name for c in root.children] == ["DummyRoot", "Second", "Third"]
    assert root.children[2].text is None and not root.children[2].children


def test_bom_before_first_tag() -> None:
    data, root = load("bom_prefix.fc")
    assert root.text == "\xef\xbb\xbf"
    assert write_tree(root) == data


def test_text_with_children() -> None:
    _, root = load("text_and_children.cfg")
    config = root.children[0]
    assert config.text == "text before"
    assert config.children[0].name == "Child"


def test_cdata_block() -> None:
    _, root = load("cdata.cfg")
    config = root.children[0]
    assert child(config, "Blob").data == b"<a>\x00\x01\xff"
    assert child(config, "After").text == "1"


def test_cdata_cut_short_raises() -> None:
    with pytest.raises(ReadError):
        read_tree(b"<A>CDATA[\x10\x00\x00\x00abc")
    with pytest.raises(ReadError):
        read_tree(b"<A>CDATA[\x01")


def test_unclosed_nodes() -> None:
    data, root = load("unclosed_root.cfg")
    config = root.children[0]
    assert config.closed is False
    assert child(config, "Inner").closed is False
    assert child(config, "Name").closed is True
    assert write_tree(root) == data


def test_tail_and_lf_endings() -> None:
    _, root = load("no_crlf.cfg")
    assert root.children[0].tail == b"\n"
    assert root.children[0].children[0].tail == b""


def test_stray_less_than_stays_in_text() -> None:
    data = b"<A>1 < 2</A>\r\n"
    root = read_tree(data)
    assert root.children[0].text == "1 < 2"
    assert write_tree(root) == data


def test_verbatim_node_is_written_exactly() -> None:
    root = TagNode(name="")
    root.children.append(TagNode(name="Raw", verbatim=b"<Weird>x</Weird>  \r\n"))
    root.children.append(TagNode(name="A", text="1"))
    assert write_tree(root) == b"<Weird>x</Weird>  \r\n<A>1</A>\r\n"


def test_deep_tree_does_not_recurse() -> None:
    depth = 5000
    data = b"<a>" * depth + b"</a>" * depth
    assert write_tree(read_tree(data)) == data


def random_node(rng: random.Random, depth: int) -> bytes:
    name = rng.choice([b"a", b"Common [ModelCommon]", b"D;", b"x.y"])
    ws = [b"", b" ", b"RN", b"RN  ", b"T"]
    tail = rng.choice(ws).replace(b"RN", b"\r\n").replace(b"T", b"\t")
    if rng.random() < 0.15:
        return b"<" + name + b"/>" + tail
    head = rng.choice(ws).replace(b"RN", b"\r\n").replace(b"T", b"\t")
    body = b""
    if rng.random() < 0.5:
        body = rng.choice([b"1", b"a b", b"\x01\xf9", b"&lt;x&gt;"]) + rng.choice([b"", b" "])
    if depth < 4:
        body += b"".join(random_node(rng, depth + 1) for _ in range(rng.randint(0, 3)))
    close = b"</>" if rng.random() < 0.2 else b"</" + name + b">"
    return b"<" + name + b">" + head + body + close + tail


def test_random_well_formed_trees_round_trip() -> None:
    rng = random.Random(3)
    for _ in range(300):
        data = b"".join(random_node(rng, 0) for _ in range(rng.randint(1, 3)))
        assert write_tree(read_tree(data)) == data, data


@pytest.mark.corpus
def test_corpus_round_trip() -> None:
    game = Path(os.environ["ANNO117_GAME_DIR"])
    rng = random.Random(7)
    failures: list[str] = []
    for ext, count in (("cfg", 300), ("ifo", 300), ("fc", 200)):
        files = sorted(game.rglob(f"*.{ext}"))
        for path in rng.sample(files, min(count, len(files))):
            data = path.read_bytes()
            if write_tree(read_tree(data)) != data:
                failures.append(str(path))
    assert failures == []
