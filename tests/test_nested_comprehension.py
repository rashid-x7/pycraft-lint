"""Exhaustive tests for the NestedComprehensionDepth rule (CMP001)."""

from __future__ import annotations

import ast
import textwrap
from pathlib import Path

import pytest

from pycraft_lint.rules import (
    BaseRule,
    NestedComprehensionDepth,
    Severity,
    Violation,
)

RULE = NestedComprehensionDepth()


def analyze(source: str, file_path: Path = Path("test.py")) -> list[Violation]:
    """Parse ``source`` and run the rule."""
    tree = ast.parse(textwrap.dedent(source))
    return RULE.check(tree, file_path)


# --------------------------------------------------------------------------- #
# Negative cases — must NOT be flagged (depth <= 2)
# --------------------------------------------------------------------------- #


class TestShallowComprehensionsIgnored:
    def test_no_comprehension(self):
        assert analyze("x = 1\n") == []

    def test_single_level_listcomp(self):
        assert analyze("[x for x in range(10)]\n") == []

    def test_single_level_setcomp(self):
        assert analyze("{x for x in range(10)}\n") == []

    def test_single_level_dictcomp(self):
        assert analyze("{k: v for k, v in items}\n") == []

    def test_single_level_genexp_not_flagged(self):
        # Generators are intentionally not in scope (not a comp literal).
        assert analyze("sum(x for x in range(10))\n") == []

    def test_two_level_listcomp(self):
        assert analyze("[[c for c in row] for row in matrix]\n") == []

    def test_two_level_setcomp(self):
        assert analyze("{{c for c in row} for row in matrix}\n") == []

    def test_two_level_dictcomp(self):
        assert analyze("{k: [c for c in v] for k, v in data}\n") == []

    def test_two_level_mixed_types(self):
        assert analyze("{k: [c for c in v] for k, v in data}\n") == []

    def test_sibling_comprehensions_do_not_accumulate(self):
        # Two separate single-level comps must each be depth 1, not 2.
        src = "a = [x for x in r]\nb = [y for y in s]\n"
        assert analyze(src) == []

    def test_two_separate_two_level_comps(self):
        src = (
            "a = [[c for c in r] for r in m]\n"
            "b = [[c for c in r] for r in n]\n"
        )
        assert analyze(src) == []


# --------------------------------------------------------------------------- #
# Positive cases — must be flagged (depth > 2)
# --------------------------------------------------------------------------- #


class TestDeepComprehensionsFlagged:
    def test_three_level_listcomp(self):
        v = analyze("[[[c for c in r] for r in g] for g in t]\n")
        assert len(v) == 1
        assert v[0].rule_id == "CMP001"

    def test_three_level_setcomp(self):
        v = analyze("{{{c for c in r} for r in g} for g in t}\n")
        assert len(v) == 1

    def test_three_level_dictcomp(self):
        v = analyze(
            "{k: {k2: {k3: v for k3, v in a} for k2, v in b} for k, v in c}\n"
        )
        assert len(v) >= 1

    def test_four_level_listcomp(self):
        v = analyze("[[[[c for c in r] for r in g] for g in t] for t in q]\n")
        # All three inner levels (depths 2,3,4) exceed... actually only
        # depths >2 flag: the outer comp at depth 4, plus nested at 3.
        assert len(v) >= 1
        assert all(x.rule_id == "CMP001" for x in v)

    def test_mixed_list_in_dict_in_list(self):
        v = analyze("[{k: [c for c in v] for k, v in r} for r in m]\n")
        assert len(v) == 1  # outer is depth 3

    def test_nested_inside_function(self):
        v = analyze(
            """
            def f(data):
                return [[[c for c in r] for r in g] for g in data]
            """
        )
        assert len(v) == 1

    def test_multiple_independent_deep_comps(self):
        src = (
            "a = [[[c for c in r] for r in g] for g in t]\n"
            "b = [[[c for c in r] for r in g] for g in t]\n"
        )
        v = analyze(src)
        assert len(v) == 2  # one per deep comp

    def test_message_includes_depth(self):
        v = analyze("[[[c for c in r] for r in g] for g in t]\n")
        assert "3 levels" in v[0].message

    def test_line_and_column_accurate(self):
        v = analyze("[[[c for c in r] for r in g] for g in t]\n")
        # The rule flags the comprehension *whose* depth exceeds 2 — i.e.
        # the innermost one. In '[[[c ... ' the third '[' (the innermost
        # comp) is at column 2.
        assert v[0].line_number == 1
        assert v[0].col_offset == 2

    def test_file_path_propagated(self):
        path = Path("deep/module.py")
        v = analyze("[[[c for c in r] for r in g] for g in t]\n", file_path=path)
        assert v[0].file_path == path

    def test_severity_is_warning_by_default(self):
        v = analyze("[[[c for c in r] for r in g] for g in t]\n")
        assert v[0].severity == Severity.WARNING

    def test_nested_comprehension_in_iterable(self):
        # The inner comp lives in the iterable, not the element expr.
        # It's still depth 2 outer + 1 inner = 3 at the innermost.
        v = analyze("[x for x in [y for y in [z for z in a]]]\n")
        assert len(v) >= 1


# --------------------------------------------------------------------------- #
# Rule contract
# --------------------------------------------------------------------------- #


class TestRuleContract:
    def test_is_a_base_rule(self):
        assert isinstance(RULE, BaseRule)

    def test_rule_id_is_cmp001(self):
        assert RULE.rule_id == "CMP001"

    def test_rule_has_name(self):
        assert RULE.name == "nested-comprehension-depth"

    def test_returns_list_of_violations(self):
        v = analyze("[[[c for c in r] for r in g] for g in t]\n")
        assert isinstance(v, list)
        assert all(isinstance(x, Violation) for x in v)

    def test_rule_is_stateless_across_calls(self):
        src = "[[[c for c in r] for r in g] for g in t]\n"
        first = RULE.check(ast.parse(src), Path("a.py"))
        second = RULE.check(ast.parse(src), Path("b.py"))
        assert len(first) == 1
        assert len(second) == 1
        assert first[0].file_path == Path("a.py")
        assert second[0].file_path == Path("b.py")

    def test_empty_module(self):
        assert analyze("") == []

    def test_does_not_descend_into_strings(self):
        src = 'doc = "[[c for c in r] for r in g]"\n'
        assert analyze(src) == []
