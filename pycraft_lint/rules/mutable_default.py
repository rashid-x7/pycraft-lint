"""Rule: mutable default arguments.

Flags function definitions that use a mutable container (``list``, ``dict``,
or ``set`` literal) as a default argument value. Such defaults are evaluated
once at definition time and shared across all calls, which is a classic
Python footgun:

>>> def f(items=[]):  # shared across every call!
...     items.append(1)
...     return items

Recommended fix: use ``None`` as a sentinel and create the container inside
the body.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import List, Tuple

from .base import BaseRule, Severity, Violation

__all__ = ["MutableDefaultArg"]


# AST node types that represent a mutable literal default. We match on the
# literal forms ([] / {} / {1, 2}) rather than names or calls, so a default
# of ``list()`` or ``dict()`` is *not* flagged — those are calls, and the
# call expression itself is re-evaluated each time only if... actually they
# are also evaluated once, but by convention the dangerous and idiomatic
# case is the literal form, which is what we target here.
_MUTABLE_LITERAL_TYPES: Tuple[type, ...] = (ast.List, ast.Dict, ast.Set)


class MutableDefaultArg(BaseRule):
    """Flag ``def``/``async def`` with a mutable container as a default.

    A default is flagged when its value is one of:
        * ``ast.List``   — ``[]`` or ``[1, 2]``
        * ``ast.Dict``   — ``{}`` or ``{"a": 1}``
        * ``ast.Set``    — ``{1, 2}`` (note: ``{}`` parses as Dict, not Set)

    Safe defaults such as ``None``, integers, floats, strings, bytes,
    booleans, tuples, frozensets, names, and calls are ignored.
    """

    rule_id: str = "MUT001"
    name: str = "mutable-default-arg"
    default_severity: str = Severity.WARNING

    def check(self, tree: ast.AST, file_path: Path) -> List[Violation]:
        visitor = _MutableDefaultVisitor(
            rule_id=self.rule_id,
            severity=self.default_severity,
            file_path=file_path,
        )
        visitor.visit(tree)
        return visitor.violations


class _MutableDefaultVisitor(ast.NodeVisitor):
    """Internal visitor that collects :class:`Violation` for each match.

    Kept separate from :class:`MutableDefaultArg` so the rule object stays
    stateless and reusable across files; the per-file state lives on the
    visitor instance instead.
    """

    def __init__(
        self, rule_id: str, severity: str, file_path: Path
    ) -> None:
        self.rule_id = rule_id
        self.severity = severity
        self.file_path = file_path
        self.violations: List[Violation] = []

    def _check_defaults(self, node: ast.AST, defaults: List[ast.expr]) -> None:
        for default in defaults:
            if isinstance(default, _MUTABLE_LITERAL_TYPES):
                type_name = type(default).__name__.lower()
                self.violations.append(
                    Violation(
                        file_path=self.file_path,
                        line_number=default.lineno,
                        col_offset=default.col_offset,
                        rule_id=self.rule_id,
                        message=(
                            f"Mutable default argument of type '{type_name}' "
                            f"shares state across calls; use None and create "
                            f"the container inside the function body"
                        ),
                        severity=self.severity,
                    )
                )

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._inspect_args(node)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._inspect_args(node)
        self.generic_visit(node)

    def _inspect_args(self, node: ast.AST) -> None:
        """Inspect both positional and keyword defaults of a function.

        ``node.args.args``      — positional parameters (right-aligned
                                  against ``node.args.defaults``).
        ``node.args.defaults``  — defaults for the trailing positional args.
        ``node.args.kw_defaults``— defaults for keyword-only args (may
                                  contain ``None`` entries for required
                                  kw-only params, so we skip those).
        """
        args = node.args  # type: ignore[attr-defined]
        # Positional defaults: each entry is the literal expression.
        self._check_defaults(node, list(args.defaults))
        # Keyword-only defaults: a None entry means "no default"; skip it.
        self._check_defaults(
            node, [d for d in args.kw_defaults if d is not None]
        )
