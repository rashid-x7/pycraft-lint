"""Exhaustive tests for the FunctionComplexityScore rule (CPX001)."""

from __future__ import annotations

import ast
import textwrap
from pathlib import Path

import pytest

from pycraft_lint.rules import (
    BaseRule,
    FunctionComplexityScore,
    Severity,
    Violation,
)

RULE = FunctionComplexityScore()


def analyze(source: str, file_path: Path = Path("test.py")) -> list[Violation]:
    """Parse ``source`` and run the rule."""
    tree = ast.parse(textwrap.dedent(source))
    return RULE.check(tree, file_path)


def _ifs(n: int, kind: str = "if") -> str:
    """Return a function body with ``n`` sequential ``if`` statements."""
    return "def f():\n" + "".join(f"    {kind} x: pass\n" for _ in range(n))


# --------------------------------------------------------------------------- #
# Boundary behavior — score == 10 ignored, score == 11 flagged
# --------------------------------------------------------------------------- #


class TestThresholdBoundary:
    def test_baseline_only_score_1(self):
        assert analyze("def f():\n    pass\n") == []

    def test_score_exactly_10_not_flagged(self):
        # 9 ifs + 1 baseline = 10  -> NOT flagged (rule is strictly > 10)
        assert analyze(_ifs(9)) == []

    def test_score_exactly_11_flagged(self):
        # 10 ifs + 1 baseline = 11 -> flagged
        v = analyze(_ifs(10))
        assert len(v) == 1
        assert "11" in v[0].message

    def test_message_reports_score(self):
        v = analyze(_ifs(15))  # score 16
        assert "16" in v[0].message


# --------------------------------------------------------------------------- #
# Each branch construct contributes exactly +1
# --------------------------------------------------------------------------- #


class TestBranchCounting:
    def test_if_counts(self):
        # 1 if + baseline = 2 -> not flagged, but verify no false positive.
        assert analyze("def f():\n    if x: pass\n") == []

    def test_while_counts(self):
        src = "def f():\n" + "".join(
            "    while x: pass\n" for _ in range(10)
        )
        assert len(analyze(src)) == 1  # 10 whiles + baseline = 11

    def test_for_counts(self):
        src = "def f():\n" + "".join(
            "    for _ in y: pass\n" for _ in range(10)
        )
        assert len(analyze(src)) == 1

    def test_async_for_counts(self):
        src = "async def f():\n" + "".join(
            "    async for _ in y: pass\n" for _ in range(10)
        )
        assert len(analyze(src)) == 1

    def test_and_operator_counts(self):
        # One `if` with 9 `and` operators = 1 + 9 + 1 baseline = 11.
        conds = " and ".join(["x"] * 10)
        src = f"def f():\n    if {conds}: pass\n"
        v = analyze(src)
        assert len(v) == 1
        assert "11" in v[0].message

    def test_or_operator_counts(self):
        conds = " or ".join(["x"] * 10)
        src = f"def f():\n    if {conds}: pass\n"
        v = analyze(src)
        assert len(v) == 1

    def test_except_handler_counts(self):
        src = (
            "def f():\n"
            "    try:\n"
            "        pass\n"
            + "".join("    except E: pass\n" for _ in range(10))
        )
        v = analyze(src)
        assert len(v) == 1  # 10 except + 1 baseline = 11

    def test_mixed_branches_sum_correctly(self):
        # 3 if + 2 for + 2 while + 2 except + 1 and = 10 -> +1 baseline = 11
        src = (
            "def f():\n"
            "    try:\n"
            "        for _ in a:\n"
            "            for _ in b:\n"
            "                while c:\n"
            "                    while d:\n"
            "                        if e and f:\n"
            "                            pass\n"
            "                        if g:\n"
            "                            pass\n"
            "                        if h:\n"
            "                            pass\n"
            "    except E1:\n"
            "        pass\n"
            "    except E2:\n"
            "        pass\n"
        )
        v = analyze(src)
        # If the rule correctly counts, this is flagged.
        assert len(v) == 1


# --------------------------------------------------------------------------- #
# Scope behavior
# --------------------------------------------------------------------------- #


class TestScopeBehavior:
    def test_async_function_evaluated(self):
        # Async function with 10 ifs should be flagged.
        src = "async def f():\n" + "".join(
            "    if x: pass\n" for _ in range(10)
        )
        assert len(analyze(src)) == 1

    def test_method_in_class_evaluated(self):
        src = (
            "class C:\n"
            + "".join(
                f"    def m{i}(self):\n        pass\n" for i in range(5)
            )
            + "    def big(self):\n"
            + "".join("        if x: pass\n" for _ in range(11))
        )
        v = analyze(src)
        assert len(v) == 1
        assert v[0].line_number > 5  # points at the 'big' method

    def test_multiple_functions_evaluated_independently(self):
        src = (
            "def small():\n    pass\n"
            + (
                "def big():\n"
                + "".join("    if x: pass\n" for _ in range(11))
            )
        )
        v = analyze(src)
        assert len(v) == 1
        # 'small' occupies lines 1-2, so 'def big' starts on line 3.
        assert v[0].line_number == 3

    def test_no_function_not_flagged(self):
        # Module-level ifs (outside any function) are not in scope.
        src = "".join("if x: pass\n" for _ in range(50))
        assert analyze(src) == []

    def test_function_with_zero_branches_not_flagged(self):
        assert analyze("def f():\n    return 1\n") == []


# --------------------------------------------------------------------------- #
# Metadata and contract
# --------------------------------------------------------------------------- #


class TestRuleContract:
    def test_is_a_base_rule(self):
        assert isinstance(RULE, BaseRule)

    def test_rule_id_is_cpx001(self):
        assert RULE.rule_id == "CPX001"

    def test_rule_has_name(self):
        assert RULE.name == "function-complexity"

    def test_returns_list_of_violations(self):
        v = analyze(_ifs(20))
        assert isinstance(v, list)
        assert all(isinstance(x, Violation) for x in v)

    def test_rule_is_stateless_across_calls(self):
        src = _ifs(15)
        first = RULE.check(ast.parse(src), Path("a.py"))
        second = RULE.check(ast.parse(src), Path("b.py"))
        assert len(first) == 1
        assert len(second) == 1
        assert first[0].file_path == Path("a.py")
        assert second[0].file_path == Path("b.py")

    def test_violation_is_frozen(self):
        v = analyze(_ifs(20))[0]
        with pytest.raises(Exception):
            v.severity = "ERROR"  # type: ignore[misc]

    def test_violation_fields_populated(self):
        v = analyze(_ifs(20))[0]
        assert isinstance(v.file_path, Path)
        assert isinstance(v.line_number, int)
        assert isinstance(v.col_offset, int)
        assert v.rule_id == "CPX001"
        assert isinstance(v.message, str)
        assert v.severity == Severity.WARNING

    def test_empty_module(self):
        assert analyze("") == []

    def test_does_not_descend_into_strings(self):
        src = 'doc = "def f():\\n    if x: pass\\n"\n'
        assert analyze(src) == []
