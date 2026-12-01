"""The catalogs are loaded on a worker thread: their modules must not mutate module-level state."""

from __future__ import annotations

import ast
import inspect
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import ModuleType

import pytest

from anno117_tools.core.game_data import asset_index, condition_catalog, sequence_catalog
from anno117_tools.core.materials import fxm_parser, shader_catalog

_MUTATORS = {"append", "add", "update", "pop", "clear", "extend", "insert", "remove", "setdefault", "popitem"}


@pytest.mark.parametrize("module", [asset_index, condition_catalog, sequence_catalog, shader_catalog, fxm_parser])
def test_no_module_state_is_mutated(module: ModuleType) -> None:
    tree = ast.parse(inspect.getsource(module))
    names = {
        target.id
        for node in tree.body
        if isinstance(node, ast.Assign | ast.AnnAssign)
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        if isinstance(target, ast.Name)
    }
    for node in ast.walk(tree):
        assert not isinstance(node, ast.Global)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _MUTATORS:
            assert not (isinstance(node.func.value, ast.Name) and node.func.value.id in names), ast.unparse(node)
        if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store | ast.Del):
            assert not (isinstance(node.value, ast.Name) and node.value.id in names), ast.unparse(node)


def test_concurrent_sequence_catalog_builds_agree(tmp_path: Path) -> None:
    xml = tmp_path / "datasets.xml"
    xml.write_text(
        "<Root><DataSet><Name>SequenceAction</Name><Items><Item><Name>Cook</Name><Id>15</Id></Item></Items>"
        "</DataSet></Root>",
        encoding="utf-8",
    )
    with ThreadPoolExecutor(max_workers=8) as pool:
        built = list(pool.map(lambda _i: sequence_catalog.SequenceCatalog.build(xml), range(32)))
    assert all(c.actions() == [(15, "Cook")] for c in built)
