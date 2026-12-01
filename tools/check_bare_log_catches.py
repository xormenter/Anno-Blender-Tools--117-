"""List ``except`` blocks whose body only logs: failures the user never sees (they should use ``report_error``).

    .venv\\Scripts\\python tools/check_bare_log_catches.py [paths...]

A block counts when every statement is a ``log.*`` / ``logger.*`` call, optionally followed by a bare flow
statement (``pass``, ``continue``, ``break``, ``return`` of nothing or a constant / empty container).
``core`` is listed separately: it cannot import ``bridge``, its failures surface through the callers.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "anno117_tools"
_LOGGERS = frozenset({"log", "logger", "logging"})


def _is_log_call(node: ast.stmt) -> bool:
    if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
        return False
    func = node.value.func
    return isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in _LOGGERS


def _is_plain_exit(node: ast.stmt) -> bool:
    if isinstance(node, ast.Pass | ast.Continue | ast.Break):
        return True
    if not isinstance(node, ast.Return):
        return False
    value = node.value
    if value is None or isinstance(value, ast.Constant):
        return True
    if isinstance(value, ast.List | ast.Tuple | ast.Set):
        return not value.elts
    return isinstance(value, ast.Dict) and not value.keys


def log_only_catches(source: str) -> Iterator[int]:
    """Line numbers of the ``except`` clauses of ``source`` that only log."""
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.ExceptHandler) or not node.body:
            continue
        body = node.body[:-1] if _is_plain_exit(node.body[-1]) else node.body
        if body and all(_is_log_call(statement) for statement in body):
            yield node.lineno


def main(arguments: list[str]) -> int:
    roots = [Path(a).resolve() for a in arguments] or [PACKAGE]
    files = sorted(f for r in roots for f in ([r] if r.is_file() else r.rglob("*.py")) if "vendor" not in f.parts)
    found: dict[bool, list[str]] = {False: [], True: []}
    for file in files:
        shown = file.relative_to(ROOT) if file.is_relative_to(ROOT) else file
        for line in sorted(log_only_catches(file.read_text(encoding="utf-8"))):
            found["core" in shown.parts].append(f"{shown.as_posix()}:{line}")
    for in_core, title in ((False, "bridge / ui / other"), (True, "core (cannot use report_error)")):
        sys.stdout.write(f"# {title}: {len(found[in_core])}\n")
        sys.stdout.writelines(f"{entry}\n" for entry in found[in_core])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
