from __future__ import annotations

from anno117_tools.core.domain.color_graph import sample_color_graph

KEYS = [(1.0, (0.0, 1.0, 0.0, 1.0)), (0.0, (1.0, 0.0, 0.0, 0.0))]  # deliberately unsorted


def test_empty_graph() -> None:
    assert sample_color_graph([], 0.5) is None


def test_default_is_lowest_t_key() -> None:
    assert sample_color_graph(KEYS, None) == (1.0, 0.0, 0.0, 0.0)


def test_interpolates_and_clamps() -> None:
    assert sample_color_graph(KEYS, 0.5) == (0.5, 0.5, 0.0, 0.5)
    assert sample_color_graph(KEYS, -1.0) == (1.0, 0.0, 0.0, 0.0)
    assert sample_color_graph(KEYS, 2.0) == (0.0, 1.0, 0.0, 1.0)
