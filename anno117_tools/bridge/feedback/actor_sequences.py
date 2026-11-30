"""The sequence ids the actor of a feedback config can play (its unit cfg's own sequences)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .feedback_nodes import config_guids, sub_nodes
from .feedback_services import unit_resolver, unit_sequences

if TYPE_CHECKING:
    from bpy.types import Context


def actor_sequence_ids(context: Context, group: Any, config: int) -> list[int] | None:
    """Sequence ids of the first resolvable actor of ``config`` (over all its unit cfgs); None when unresolved."""
    resolver = unit_resolver(context)
    if resolver is None:
        return None
    nodes = sub_nodes(group.anno.element.sub_elements)
    if not 0 <= config < len(nodes):
        return None
    for guid, _variation in config_guids(nodes, nodes[config]):
        found: list[int] = []
        for cfg in dict.fromkeys(resolver.unit_cfgs(guid)):
            sequences = unit_sequences(context, cfg)
            if sequences is not None:
                found.extend(i for i in sequences.ids() if i not in found)
        if found:
            return found
    return None
