"""Core AST parsing for pycraft-lint.

This module provides :class:`CodeAnalyzer`, a small wrapper around the
standard-library :mod:`ast` module that reads a source file safely and
parses it into an Abstract Syntax Tree, plus :class:`Runner` which
orchestrates analysis across one or more files.
"""

from __future__ import annotations

import ast
import logging
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Union

from .rules import BaseRule, Violation
from .rules.complexity import FunctionComplexityScore
from .rules.mutable_default import MutableDefaultArg
from .rules.nested_comprehension import NestedComprehensionDepth

logger = logging.getLogger(__name__)

# ast.parse expects str input; this encoding is a sensible default for source
# files and also satisfies any PEP 263 coding declarations when present.
DEFAULT_ENCODING = "utf-8"


class ParseError(Exception):
    """Raised when a source file cannot be read or parsed into an AST."""


class CodeAnalyzer:
    """Read a Python source file and expose its parsed AST.

    Parameters
    ----------
    file_path:
        Path to a ``.py`` file (or any text file containing Python source).

    Notes
    -----
    Reading and parsing are deferred until :meth:`parse` (or :meth:`tree`)
    is called, so constructing an instance is cheap and never raises. This
    keeps the analyzer friendly for batch use over many files.
    """

    def __init__(self, file_path: Union[str, Path]) -> None:
        self.file_path: Path = Path(file_path)
        self._tree: Optional[ast.AST] = None
        self._source: Optional[str] = None

    def read(self) -> str:
        """Return the file's source text.

        The file is opened as UTF-8. If that fails with a
        :class:`UnicodeDecodeError`, we retry once with the locale default
        encoding and ``errors="replace"`` so that a malformed file never
        crashes the analyzer. The decoded text is cached for reuse.

        Raises
        ------
        ParseError
            If the file does not exist or cannot be read at all.
        """
        if self._source is not None:
            return self._source

        try:
            self._source = self.file_path.read_text(encoding=DEFAULT_ENCODING)
        except UnicodeDecodeError:
            logger.warning(
                "%s is not valid UTF-8; falling back to replacement decoding.",
                self.file_path,
            )
            self._source = self.file_path.read_text(
                encoding=DEFAULT_ENCODING, errors="replace"
            )
        except OSError as exc:
            raise ParseError(f"Cannot read file: {self.file_path}") from exc

        return self._source

    def parse(self) -> ast.AST:
        """Parse the source file into an AST and cache it.

        Returns
        -------
        ast.AST
            The root node (typically :class:`ast.Module`) of the parsed tree.

        Raises
        ------
        ParseError
            If reading or parsing fails. :class:`SyntaxError` from
            ``ast.parse`` is wrapped so callers only need to handle one
            exception type.
        """
        if self._tree is not None:
            return self._tree

        source = self.read()
        try:
            self._tree = ast.parse(source, filename=str(self.file_path))
        except SyntaxError as exc:
            raise ParseError(
                f"Failed to parse {self.file_path}: {exc.msg} "
                f"(line {exc.lineno})"
            ) from exc

        return self._tree

    def tree(self) -> ast.AST:
        """Return the parsed AST node (alias for :meth:`parse`).

        This is the primary read-only accessor used by checks and visitors.
        """
        return self.parse()


#: The default rule set the runner applies to every file.
DEFAULT_RULES: Sequence[BaseRule] = (
    MutableDefaultArg(),
    NestedComprehensionDepth(),
    FunctionComplexityScore(),
)


class Runner:
    """Collects Python files, runs the ruleset, and gathers violations.

    Parameters
    ----------
    rules:
        Rule instances to apply to each file. Defaults to the three
        built-in rules (``MUT001``, ``CMP001``, ``CPX001``).

    Notes
    -----
    The runner is the seam between the rule engine and the CLI. It owns
    file discovery (recursive ``.py`` collection) and the per-file
    parse → analyze pipeline, returning an immutable :class:`RunResult`
    that reporters can render however they like.

    Unreadable or syntactically invalid files are logged and skipped
    rather than raising — a single broken file must not abort a batch.
    """

    def __init__(self, rules: Sequence[BaseRule] = DEFAULT_RULES) -> None:
        self.rules: Sequence[BaseRule] = tuple(rules)

    # -- file discovery -------------------------------------------------- #

    @staticmethod
    def collect_files(path: Union[str, Path]) -> List[Path]:
        """Return all ``.py`` files at or beneath ``path``.

        A file path is returned as a single-element list; a directory is
        walked recursively. Non-existent paths raise :class:`FileNotFoundError`
        so callers can surface a clear error.
        """
        root = Path(path)
        if not root.exists():
            raise FileNotFoundError(f"Path does not exist: {root}")

        if root.is_file():
            return [root] if root.suffix == ".py" else []

        return sorted(p for p in root.rglob("*.py") if p.is_file())

    # -- execution ------------------------------------------------------- #

    def run(self, path: Union[str, Path]) -> RunResult:
        """Analyze every collected file and return a :class:`RunResult`.

        Results include violations from every rule, the total lines of
        code processed (used by ``--benchmark``), and the list of files
        that could not be parsed.
        """
        files = self.collect_files(path)
        violations: List[Violation] = []
        errors: List[str] = []
        total_loc = 0

        for file_path in files:
            analyzer = CodeAnalyzer(file_path)
            try:
                tree = analyzer.tree()
            except ParseError as exc:
                logger.warning("Skipping %s: %s", file_path, exc)
                errors.append(str(file_path))
                continue

            total_loc += _count_lines(analyzer.read())
            for rule in self.rules:
                violations.extend(rule.check(tree, file_path))

        return RunResult(
            violations=sorted(violations, key=_violation_sort_key),
            files_checked=len(files),
            files_errored=errors,
            total_loc=total_loc,
        )


class RunResult:
    """Immutable bundle of everything a run produced.

    Kept deliberately simple (no dataclass freeze machinery) so reporters
    can read it freely; mutation is unsupported by convention.
    """

    __slots__ = ("violations", "files_checked", "files_errored", "total_loc")

    def __init__(
        self,
        violations: List[Violation],
        files_checked: int,
        files_errored: List[str],
        total_loc: int,
    ) -> None:
        self.violations: List[Violation] = violations
        self.files_checked: int = files_checked
        self.files_errored: List[str] = files_errored
        self.total_loc: int = total_loc


def _count_lines(source: str) -> int:
    """Return the number of newline-separated lines in ``source``.

    A trailing newline does not add a phantom empty line, matching how
    tools like ``wc -l`` and most LOC counters behave.
    """
    if not source:
        return 0
    # ``str.splitlines`` collapses various line endings; that's what we
    # want for source counting across platforms.
    return len(source.splitlines())


def _violation_sort_key(v: Violation):
    """Order violations by file, then line, then column for stable output."""
    return (str(v.file_path), v.line_number, v.col_offset, v.rule_id)
