"""Rule: deeply nested comprehensions.

Flags list/set/dict comprehensions nested more than two levels deep.
Deeply nested comprehensions become hard to read and are often a sign
that the logic should be split into explicit loops or helper functions.

Examples
--------
A single comprehension is fine (depth 1):

>>> [x for x in range(10)]

Two levels is still acceptable (depth 2):

>>> [[c for c in row] for row in matrix]

Three or more is flagged (CMP001):

>>> [[[c for c in row] for row in grid] for grid in tensor]
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import List

from .base import BaseRule, Severity, Violation

__all__ = ["NestedComprehensionDepth"]


# All comprehension flavors share the same structural danger when nested.
# ``ast.comprehension`` (the for-clause part) is intentionally NOT in this
# set — only the outer expression forms count as a "level".
_COMPREHENSION_TYPES = (
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
)

#: Nesting at or below this depth is allowed; strictly greater is flagged.
MAX_ALLOWED_DEPTH = 2


class NestedComprehensionDepth(BaseRule):
    """Flag comprehensions nested deeper than :data:`MAX_ALLOWED_DEPTH`.

    A comprehension's depth is 1 when it stands alone, 2 when it contains
    one inner comprehension in its element expression, and so on. Any
    comprehension whose depth exceeds ``MAX_ALLOWED_DEPTH`` (default 2)
    is reported once, anchored at that comprehension's own line/column.
    """

    rule_id: str = "CMP001"
    name: str = "nested-comprehension-depth"
    default_severity: str = Severity.WARNING

    def check(self, tree: ast.AST, file_path: Path) -> List[Violation]:
        visitor = _NestedComprehensionVisitor(
            rule_id=self.rule_id,
            severity=self.default_severity,
            file_path=file_path,
        )
        visitor.visit(tree)
        return visitor.violations


class _NestedComprehensionVisitor(ast.NodeVisitor):
    """Tracks current comprehension nesting depth as it walks the tree.

    The depth counter is incremented when we enter a comprehension's
    *element* expression (the part before ``for``) and decremented on
    exit, so sibling comprehensions don't accrue each other's depth.
    """

    def __init__(
        self, rule_id: str, severity: str, file_path: Path
    ) -> None:
        self.rule_id = rule_id
        self.severity = severity
        self.file_path = file_path
        self.violations: List[Violation] = []
        self._depth = 0

    def _enter_comp(self, node: ast.AST) -> None:
        self._depth += 1
        if self._depth > MAX_ALLOWED_DEPTH:
            self.violations.append(
                Violation(
                    file_path=self.file_path,
                    line_number=node.lineno,
                    col_offset=node.col_offset,
                    rule_id=self.rule_id,
                    message=(
                        f"Comprehension nested {self._depth} levels deep "
                        f"(max allowed is {MAX_ALLOWED_DEPTH}); consider "
                        f"extracting into explicit loops or a helper"
                    ),
                    severity=self.severity,
                )
            )

    def _exit_comp(self) -> None:
        self._depth -= 1

    def visit_ListComp(self, node: ast.ListComp) -> None:
        self._enter_comp(node)
        self.generic_visit(node)
        self._exit_comp()

    def visit_SetComp(self, node: ast.SetComp) -> None:
        self._enter_comp(node)
        self.generic_visit(node)
        self._exit_comp()

    def visit_DictComp(self, node: ast.DictComp) -> None:
        self._enter_comp(node)
        self.generic_visit(node)
        self._exit_comp()

    # ``ast.comprehension`` (the for/for-if clauses) is a separate node type
    # that we deliberately do not override: it is not itself a new nesting
    # level. generic_visit() inside the handlers above still walks it so any
    # comprehension hiding in the iterable expression is counted correctly.
