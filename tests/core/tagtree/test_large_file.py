from __future__ import annotations

import time

import pytest

from anno117_tools.core.tagtree.tag_reader import read_tree
from anno117_tools.core.tagtree.tag_writer import write_tree

ITEM = (
    b"<Config><ConfigType>MODEL</ConfigType>\r\n<Name>part_0123456</Name>\r\n"
    b"<Position.x>1.25</Position.x>\r\n</Config>\r\n"
)


@pytest.mark.slow
def test_100_mb_file_parses_in_linear_time() -> None:
    count = 100 * 1024 * 1024 // len(ITEM) + 1
    data = b"<Models>" + ITEM * count + b"</Models>\r\n"
    assert len(data) >= 100 * 1024 * 1024
    start = time.perf_counter()
    root = read_tree(data)
    elapsed = time.perf_counter() - start
    assert elapsed < 30
    assert len(root.children[0].children) == count
    assert write_tree(root) == data


def test_scaling_is_not_quadratic() -> None:
    small = b"<M>" + ITEM * 2000 + b"</M>"
    big = b"<M>" + ITEM * 20000 + b"</M>"
    t0 = time.perf_counter()
    read_tree(small)
    t1 = time.perf_counter()
    read_tree(big)
    t2 = time.perf_counter()
    assert (t2 - t1) < max(t1 - t0, 0.005) * 40  # 10x the data, far below 100x the time
