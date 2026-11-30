"""Which feedback steps reference a dummy by name (16 §8.2)."""

from __future__ import annotations

from dataclasses import dataclass

from .feedback_nodes import (
    CONFIG,
    child_nodes,
    loop_containers,
    node_int,
    step_dummy_targets,
    step_rows,
    step_type_name,
)
from .sub_node import SubNode


@dataclass(frozen=True, slots=True)
class DummyUsage:
    """One step field pointing at a dummy; ``config``/``loop``/``step`` are 0-based positions."""

    config: int
    loop: int
    step: int
    step_type: str
    field: str

    @property
    def label(self) -> str:
        """``"Config 0 · Loop 0 · step 3 Walk target"``."""
        field = self.field.removesuffix("Dummy").lower() or self.field
        return f"Config {self.config} · Loop {self.loop} · step {self.step} {self.step_type} {field}"


def dummy_usages(nodes: list[SubNode], dummy_name: str) -> list[DummyUsage]:
    """Every step field of every config that names ``dummy_name``."""
    found: list[DummyUsage] = []
    if not dummy_name:
        return found
    for config_number, config in enumerate(child_nodes(nodes, -1, CONFIG)):
        for loop_number, container in enumerate(loop_containers(nodes, config)):
            for step_number, (node, _depth) in enumerate(step_rows(nodes, container)):
                for key, name in step_dummy_targets(node):
                    if name == dummy_name:
                        type_name = step_type_name(node_int(node, "elementType"))
                        found.append(DummyUsage(config_number, loop_number, step_number, type_name, key))
    return found
