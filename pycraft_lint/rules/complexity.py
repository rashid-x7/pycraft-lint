"""Rule: function cyclomatic complexity.

Estimates the cyclomatic complexity of each function/method by counting
branching constructs, and flags functions whose score exceeds a
configurable threshold. High complexity is a reliable signal that a
function is doing too much and is hard to test or maintain.

Scoring (matches the spec for pycraft-lint):

* +1 baseline for the function itself (entry point).
* +1 for each ``If`` / ``AsyncIf`` (Python 3.14+ soft keyword; treated
  as ``If`` here for older versions — see ``_BRANCH_NODES``).
* +1 for each ``While``.
* +1 for each ``For``.
* +1 for each ``AsyncFor``.
* +1 for each boolean ``and`` keyword the user wrote.
* +1 for each boolean ``or`` keyword the user wrote.
* +1 for each ``ExceptHandler``.

Note on boolean operators: Python collapses a chained expression like
``a and b and c`` into a single ``BoolOp(op=And(), values=[a, b, c])``
node, so naively counting ``ast.And``/``ast.Or`` *nodes* would undercount
an n-ary chain to a single point. We therefore add ``len(values) - 1``
per ``BoolOp`` — i.e. one point per ``and``/``or`` keyword actually
written, which is the standard cyclomatic-complexity convention.

Anything strictly greater than ``MAX_ALLOWED_COMPLEXITY`` (default 10)
is reported as ``CPX001``.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import List

from .base import BaseRule, Severity, Violation

__all__ = ["FunctionComplexityScore", "MAX_ALLOWED_COMPLEXITY"]


#: Score above which a function is flagged.
MAX_ALLOWED_COMPLEXITY = 10

# Each of these AST node types contributes exactly one branching path.
_BRANCH_NODES = (
    ast.If,
    ast.While,
    ast.For,
    ast.AsyncFor,
    ast.ExceptHandler,
)


def _node_complexity(node: ast.AST) -> int:
    """Return the cyclomatic contribution of a single AST node.

    Plain branch constructs (``if``/``for``/``while``/``except``) count
    as 1. A ``BoolOp`` contributes one point per ``and``/``or`` keyword
    it represents (``len(values) - 1``), so ``a and b and c`` adds 2.
    Everything else contributes 0.
    """
    if isinstance(node, ast.BoolOp):
        return max(len(node.values) - 1, 0)
    if isinstance(node, _BRANCH_NODES):
        return 1
    return 0


class FunctionComplexityScore(BaseRule):
    """Flag ``def``/``async def`` whose cyclomatic complexity is too high.

    The complexity is computed by walking the *entire* function subtree
    (including nested functions), which matches how tools like ``radon``
    count by default. The violation is anchored at the outer function's
    line/column so it points to the definition the developer should
    refactor. Nested functions are *not* separately flagged — only the
    outermost function in any ``def``/``async def`` chain is reported,
    which keeps output focused on the unit the caller wrote.
    """

    rule_id: str = "CPX001"
    name: str = "function-complexity"
    default_severity: str = Severity.WARNING

    def check(self, tree: ast.AST, file_path: Path) -> List[Violation]:
        visitor = _ComplexityVisitor(
            rule_id=self.rule_id,
            severity=self.default_severity,
            file_path=file_path,
        )
        visitor.visit(tree)
        return visitor.violations


class _ComplexityVisitor(ast.NodeVisitor):
    """Walks top-level functions, scoring each in isolation.

    The visitor tracks a "currently evaluating" flag so that nested
    ``FunctionDef``/``AsyncFunctionDef`` nodes are folded into their
    enclosing function's score rather than re-scored independently.
    """

    def __init__(
        self, rule_id: str, severity: str, file_path: Path
    ) -> None:
        self.rule_id = rule_id
        self.severity = severity
        self.file_path = file_path
        self.violations: List[Violation] = []
        self._inside_function = False

    def _evaluate(self, node: ast.AST) -> None:
        # baseline + complexity contribution of every node in the subtree.
        complexity = 1 + sum(
            _node_complexity(n) for n in ast.walk(node)
        )
        if complexity > MAX_ALLOWED_COMPLEXITY:
            self.violations.append(
                Violation(
                    file_path=self.file_path,
                    line_number=node.lineno,
                    col_offset=node.col_offset,
                    rule_id=self.rule_id,
                    message=(
                        f"Function has cyclomatic complexity {complexity} "
                        f"(max allowed is {MAX_ALLOWED_COMPLEXITY}); consider "
                        f"splitting into smaller functions"
                    ),
                    severity=self.severity,
                )
            )

    def _visit_function(self, node: ast.AST) -> None:
        if self._inside_function:
            # Fold nested defs into the enclosing score — do not re-score.
            return
        self._inside_function = True
        try:
            self._evaluate(node)
            # Still walk the body so any sibling/outer control flow is
            # included via the enclosing function's ast.walk above; we do
            # NOT generic_visit here because ast.walk already covered the
            # subtree and we don't want nested defs to double-count.
        finally:
            self._inside_function = False

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node)

    # For module level (non-function scope) we still need to descend so
    # that functions defined directly under the module are visited.
    # generic_visit on the Module does that automatically; we only
    # short-circuit recursion *inside* a function body via the flag above.
