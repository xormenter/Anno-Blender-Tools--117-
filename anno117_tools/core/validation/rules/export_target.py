"""Export target folder checks (B4)."""

from __future__ import annotations

from collections.abc import Iterable

from ...vfs.path_resolver import is_inside
from ..issue import Issue, Severity
from ..validation_target import ValidationTarget


class ExportTargetRule:
    """``export.no_mod_root`` and ``export.inside_game_dir``."""

    code_prefix = "export"

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        """Yield issues about the export folder."""
        if target.mod_root is None:
            yield Issue(Severity.ERROR, "export.no_mod_root", "No mod folder is set; choose one before exporting.")
            return
        if target.game_dir is not None and is_inside(target.mod_root, target.game_dir):
            yield Issue(
                Severity.ERROR,
                "export.inside_game_dir",
                "The mod folder lies inside the game folder; choose a folder outside of it.",
                path=str(target.mod_root),
            )


RULES: tuple[ExportTargetRule, ...] = (ExportTargetRule(),)
