"""Rule engine primitives for pycraft-lint.

Defines the shared :class:`Violation` data and the :class:`BaseRule`
interface that every concrete lint rule implements.
"""

from __future__ import annotations

import ast
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import List

__all__ = ["Severity", "Violation", "BaseRule"]


class Severity:
    """Constants for the standard severity levels used by :class:`Violation`."""

    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"


@dataclass(frozen=True)
class Violation:
    """A single lint finding produced by a rule.

    Attributes
    ----------
    file_path:
        Path of the source file the violation was found in.
    line_number:
        1-based line number where the issue occurs.
    col_offset:
        0-based byte column offset (matches :attr:`ast.AST.col_offset`).
    rule_id:
        Stable identifier of the rule that produced the finding, e.g.
        ``"MUT001"``.
    message:
        Human-readable description of the problem.
    severity:
        One of the :class:`Severity` levels, e.g. ``"WARNING"``.
    """

    file_path: Path
    line_number: int
    col_offset: int
    rule_id: str
    message: str
    severity: str = Severity.WARNING


class BaseRule(ABC):
    """Abstract base class for all lint rules.

    Subclasses implement :meth:`check`, which receives an already-parsed
    AST and the originating file path, and returns a (possibly empty)
    list of :class:`Violation` objects. Rules must be stateless across
    calls — they should not accumulate findings between invocations.
    """

    #: Stable identifier surfaced in :attr:`Violation.rule_id`.
    rule_id: str = "BASE000"

    #: Human-readable name, useful for reports and ``--select`` filters.
    name: str = "base-rule"

    #: Default severity applied when a rule does not override it.
    default_severity: str = Severity.WARNING

    @abstractmethod
    def check(self, tree: ast.AST, file_path: Path) -> List[Violation]:
        """Run this rule against ``tree`` and return any violations.

        Parameters
        ----------
        tree:
            The root AST node (typically :class:`ast.Module`).
        file_path:
            Path of the file ``tree`` was parsed from, used to populate
            :attr:`Violation.file_path`.

        Returns
        -------
        list[Violation]
            Findings in source order; an empty list means the file is
            clean for this rule.
        """
        raise NotImplementedError
