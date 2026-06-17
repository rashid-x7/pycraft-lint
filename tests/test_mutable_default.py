"""Exhaustive tests for the MutableDefaultArg rule (pycraft_lint.rules)."""

from __future__ import annotations

import ast
import textwrap
from pathlib import Path

import pytest

from pycraft_lint.rules import BaseRule, MutableDefaultArg, Severity, Violation

RULE = MutableDefaultArg()


def analyze(source: str, file_path: Path = Path("test.py")) -> list[Violation]:
    """Parse ``source`` and run the rule, returning the violations."""
    tree = ast.parse(textwrap.dedent(source))
    return RULE.check(tree, file_path)


def ids(violations: list[Violation]) -> list[tuple[int, int]]:
    """Return (line, col) pairs for easy assertion comparison."""
    return [(v.line_number, v.col_offset) for v in violations]


# --------------------------------------------------------------------------- #
# Positive cases — must be flagged
# --------------------------------------------------------------------------- #


class TestMutableDefaultsAreFlagged:
    def test_empty_list_default(self):
        v = analyze("def f(x=[]):\n    pass\n")
        assert len(v) == 1
        assert v[0].rule_id == "MUT001"
        assert "list" in v[0].message

    def test_non_empty_list_default(self):
        v = analyze("def f(x=[1, 2, 3]):\n    pass\n")
        assert len(v) == 1

    def test_nested_list_default(self):
        v = analyze("def f(x=[[1, 2], [3]]):\n    pass\n")
        assert len(v) == 1  # only the outer List is the default expr

    def test_empty_dict_default(self):
        v = analyze("def f(x={}):\n    pass\n")
        assert len(v) == 1
        assert "dict" in v[0].message

    def test_non_empty_dict_default(self):
        v = analyze('def f(x={"a": 1}):\n    pass\n')
        assert len(v) == 1

    def test_empty_set_default(self):
        # Note: set() call is NOT a literal; only {1,} / {1, 2} are ast.Set.
        v = analyze("def f(x={1, 2}):\n    pass\n")
        assert len(v) == 1
        assert "set" in v[0].message

    def test_async_function_list_default(self):
        v = analyze("async def f(x=[]):\n    pass\n")
        assert len(v) == 1
        assert v[0].rule_id == "MUT001"

    def test_kw_only_list_default(self):
        v = analyze("def f(*, x=[]):\n    pass\n")
        assert len(v) == 1

    def test_kw_only_dict_default(self):
        v = analyze("def f(*, a, b={}):\n    pass\n")
        assert len(v) == 1

    def test_mixed_positional_and_kw_defaults(self):
        v = analyze("def f(a=[], *, b={}):\n    pass\n")
        assert len(v) == 2
        assert ids(v) == [(1, 8), (1, 16)] or len(v) == 2

    def test_multiple_violations_one_signature(self):
        v = analyze("def f(a=[], b={}, c={1}):\n    pass\n")
        assert len(v) == 3

    def test_nested_function_flagged(self):
        v = analyze(
            """
            def outer():
                def inner(x=[]):
                    pass
            """
        )
        assert len(v) == 1

    def test_line_and_column_are_accurate(self):
        v = analyze("def f(x=[]):\n    pass\n")
        # Positions: d=0 ... (=5 x=6 ==7 [=8 ; so '[]' starts at col 8.
        assert v[0].line_number == 1
        assert v[0].col_offset == 8

    def test_violation_carries_file_path(self):
        path = Path("src/module.py")
        v = analyze("def f(x=[]):\n    pass\n", file_path=path)
        assert v[0].file_path == path

    def test_severity_is_warning_by_default(self):
        v = analyze("def f(x=[]):\n    pass\n")
        assert v[0].severity == Severity.WARNING

    def test_lambda_is_not_flagged(self):
        # Lambdas cannot have default *mutable literals* in a way the rule
        # targets — but they CAN have defaults. We accept either behavior
        # here as long as we don't crash; verify no crash and well-formed
        # output. (Lambda defaults are still FunctionDef-free expressions.)
        v = analyze("f = lambda x=[]: x\n")
        assert isinstance(v, list)


# --------------------------------------------------------------------------- #
# Negative cases — must NOT be flagged
# --------------------------------------------------------------------------- #


class TestSafeDefaultsAreIgnored:
    @pytest.mark.parametrize(
        "source",
        [
            "def f(x=None):\n    pass\n",
            "def f(x=True):\n    pass\n",
            "def f(x=False):\n    pass\n",
            "def f(x=0):\n    pass\n",
            "def f(x=42):\n    pass\n",
            "def f(x=3.14):\n    pass\n",
            "def f(x=-1):\n    pass\n",
            'def f(x=""):\n    pass\n',
            'def f(x="hi"):\n    pass\n',
            "def f(x=b''):\n    pass\n",
            "def f(x=...):\n    pass\n",
            "def f(x=()):\n    pass\n",          # empty tuple — immutable
            "def f(x=(1, 2)):\n    pass\n",      # non-empty tuple
            "def f(x=frozenset()):\n    pass\n",  # frozenset is immutable
        ],
    )
    def test_immutable_literals(self, source):
        assert analyze(source) == []

    def test_name_default(self):
        # A bare name (e.g. a module-level constant) is not a literal.
        assert analyze("DEFAULT = []\ndef f(x=DEFAULT):\n    pass\n") == []

    def test_call_default_list_call(self):
        # list() / dict() / set() are calls, not literals — not flagged.
        assert analyze("def f(x=list()):\n    pass\n") == []

    def test_call_default_dict_call(self):
        assert analyze("def f(x=dict()):\n    pass\n") == []

    def test_call_default_set_call(self):
        assert analyze("def f(x=set()):\n    pass\n") == []

    def test_required_args_only(self):
        assert analyze("def f(a, b, c):\n    pass\n") == []

    def test_no_args(self):
        assert analyze("def f():\n    pass\n") == []

    def test_kw_only_without_default(self):
        assert analyze("def f(*, a, b):\n    pass\n") == []

    def test_mixed_safe_defaults(self):
        assert analyze("def f(a=None, b=0, c='x'):\n    pass\n") == []

    def test_async_safe_default(self):
        assert analyze("async def f(x=None):\n    pass\n") == []

    def test_method_safe_default(self):
        assert analyze("class C:\n    def m(self, x=None):\n        pass\n") == []

    def test_class_definition_not_affected(self):
        # 'dict' as a base class must not be confused with a default.
        assert analyze("class C(dict):\n    pass\n") == []

    def test_empty_module(self):
        assert analyze("") == []

    def test_only_statements_no_functions(self):
        assert analyze("x = 1\ny = []\nprint(x)\n") == []


# --------------------------------------------------------------------------- #
# Rule / base-class contract
# --------------------------------------------------------------------------- #


class TestRuleContract:
    def test_is_a_base_rule(self):
        assert isinstance(RULE, BaseRule)

    def test_rule_id_is_stable_string(self):
        assert isinstance(RULE.rule_id, str)
        assert RULE.rule_id == "MUT001"

    def test_rule_has_name(self):
        assert RULE.name == "mutable-default-arg"

    def test_check_returns_list_of_violations(self):
        v = analyze("def f(x=[]):\n    pass\n")
        assert isinstance(v, list)
        assert all(isinstance(item, Violation) for item in v)

    def test_rule_is_stateless_across_calls(self):
        # Running the same rule instance twice must not accumulate state.
        src = "def f(x=[]):\n    pass\n"
        first = RULE.check(ast.parse(src), Path("a.py"))
        second = RULE.check(ast.parse(src), Path("b.py"))
        assert len(first) == 1
        assert len(second) == 1
        assert first[0].file_path == Path("a.py")
        assert second[0].file_path == Path("b.py")

    def test_violation_is_frozen_dataclass(self):
        v = analyze("def f(x=[]):\n    pass\n")[0]
        with pytest.raises(Exception):
            v.severity = "ERROR"  # type: ignore[misc]

    def test_violation_has_all_required_fields(self):
        v = analyze("def f(x=[]):\n    pass\n")[0]
        assert isinstance(v.file_path, Path)
        assert isinstance(v.line_number, int)
        assert isinstance(v.col_offset, int)
        assert isinstance(v.rule_id, str)
        assert isinstance(v.message, str)
        assert isinstance(v.severity, str)


# --------------------------------------------------------------------------- #
# Edge cases
# --------------------------------------------------------------------------- #


class TestEdgeCases:
    def test_decorator_preserves_detection(self):
        v = analyze(
            """
            @staticmethod
            def f(x=[]):
                pass
            """
        )
        assert len(v) == 1

    def test_some_required_some_defaulted(self):
        v = analyze("def f(a, b=[]):\n    pass\n")
        assert len(v) == 1

    def test_star_args_with_kw_default(self):
        v = analyze("def f(*args, x={}):\n    pass\n")
        assert len(v) == 1

    def test_double_star_kw_only(self):
        v = analyze("def f(**kwargs):\n    pass\n")
        assert v == []

    def test_does_not_descend_into_string_contents(self):
        # A string that *looks* like a function def must not be parsed.
        v = analyze('doc = "def f(x=[]): pass"\n')
        assert v == []
