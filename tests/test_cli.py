"""Tests for the pycraft-lint CLI.

Covers the top-level group (``--version``, help), the ``check`` command
(text + JSON output, ``--benchmark``, exit codes), and the integration
flow end-to-end against real source files written to a temp dir.
"""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

import pytest
from click.testing import CliRunner

from pycraft_lint import __version__
from pycraft_lint.cli import main

# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #

#: Source that triggers exactly one MUT001 and one CMP001.
DIRTY_SRC = textwrap.dedent(
    """
    def f(x=[]):
        return [[[c for c in r] for r in g] for g in x]
    """
).lstrip()

#: Source with no violations.
CLEAN_SRC = textwrap.dedent(
    """
    def clean(a=None):
        return a
    """
).lstrip()


def _write(tree_root: Path, rel: str, content: str) -> Path:
    path = tree_root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


@pytest.fixture()
def dirty_dir(tmp_path: Path) -> Path:
    _write(tmp_path, "pkg/a.py", DIRTY_SRC)
    _write(tmp_path, "pkg/b.py", CLEAN_SRC)
    return tmp_path


@pytest.fixture()
def dirty_file(tmp_path: Path) -> Path:
    return _write(tmp_path, "dirty.py", DIRTY_SRC)


@pytest.fixture()
def clean_file(tmp_path: Path) -> Path:
    return _write(tmp_path, "clean.py", CLEAN_SRC)


@pytest.fixture()
def runner() -> CliRunner:
    return CliRunner()


# --------------------------------------------------------------------------- #
# Top-level group
# --------------------------------------------------------------------------- #


class TestTopLevel:
    def test_version_option(self, runner: CliRunner) -> None:
        result = runner.invoke(main, ["--version"])
        assert result.exit_code == 0
        assert __version__ in result.output

    def test_no_subcommand_shows_help(self, runner: CliRunner) -> None:
        result = runner.invoke(main, [])
        assert result.exit_code == 0
        assert "Usage" in result.output
        assert "check" in result.output

    def test_help_lists_check(self, runner: CliRunner) -> None:
        result = runner.invoke(main, ["--help"])
        assert result.exit_code == 0
        assert "check" in result.output


# --------------------------------------------------------------------------- #
# `check` command — argument validation
# --------------------------------------------------------------------------- #


class TestCheckArguments:
    def test_missing_path_argument(self, runner: CliRunner) -> None:
        result = runner.invoke(main, ["check"])
        assert result.exit_code != 0

    def test_nonexistent_path_errors(self, runner: CliRunner) -> None:
        result = runner.invoke(main, ["check", "does/not/exist.py"])
        assert result.exit_code != 0

    def test_invalid_output_choice(self, runner: CliRunner, dirty_file: Path) -> None:
        result = runner.invoke(
            main, ["check", str(dirty_file), "--output", "xml"]
        )
        assert result.exit_code != 0


# --------------------------------------------------------------------------- #
# `check` command — text (rich) output
# --------------------------------------------------------------------------- #


class TestCheckTextOutput:
    def test_dirty_file_reports_violations(self, runner: CliRunner, dirty_file: Path) -> None:
        result = runner.invoke(main, ["check", str(dirty_file)])
        assert result.exit_code == 1  # violations present
        assert "MUT001" in result.output
        assert "CMP001" in result.output
        assert "WARNING" in result.output

    def test_text_groups_by_file(self, runner: CliRunner, dirty_dir: Path) -> None:
        result = runner.invoke(main, ["check", str(dirty_dir)])
        assert result.exit_code == 1
        # Only the dirty file should appear (clean file has no violations).
        assert "a.py" in result.output
        assert "b.py" not in result.output

    def test_text_includes_line_and_col(self, runner: CliRunner, dirty_file: Path) -> None:
        result = runner.invoke(main, ["check", str(dirty_file)])
        # Line/Col are columns in the rich table.
        assert "Line" in result.output
        assert "Col" in result.output

    def test_clean_file_text(self, runner: CliRunner, clean_file: Path) -> None:
        result = runner.invoke(main, ["check", str(clean_file)])
        assert result.exit_code == 0
        assert "No violations found" in result.output

    def test_directory_recursion(self, runner: CliRunner, dirty_dir: Path) -> None:
        # Both files live under pkg/; recursion must reach a.py.
        result = runner.invoke(main, ["check", str(dirty_dir)])
        assert result.exit_code == 1
        assert "MUT001" in result.output


# --------------------------------------------------------------------------- #
# `check` command — JSON output
# --------------------------------------------------------------------------- #


class TestCheckJsonOutput:
    def test_json_is_valid(self, runner: CliRunner, dirty_file: Path) -> None:
        result = runner.invoke(main, ["check", str(dirty_file), "--output", "json"])
        assert result.exit_code == 1
        data = json.loads(result.output)
        assert "violations" in data
        assert "summary" in data

    def test_json_contains_all_violations(self, runner: CliRunner, dirty_file: Path) -> None:
        result = runner.invoke(main, ["check", str(dirty_file), "--output", "json"])
        data = json.loads(result.output)
        rule_ids = {v["rule_id"] for v in data["violations"]}
        assert rule_ids == {"MUT001", "CMP001"}

    def test_json_violation_shape(self, runner: CliRunner, dirty_file: Path) -> None:
        result = runner.invoke(main, ["check", str(dirty_file), "--output", "json"])
        data = json.loads(result.output)
        v = data["violations"][0]
        for key in ("file", "line", "col", "rule_id", "severity", "message"):
            assert key in v
        assert isinstance(v["line"], int)
        assert isinstance(v["col"], int)

    def test_json_summary_counts(self, runner: CliRunner, dirty_file: Path) -> None:
        result = runner.invoke(main, ["check", str(dirty_file), "--output", "json"])
        data = json.loads(result.output)
        summary = data["summary"]
        assert summary["files_checked"] == 1
        assert summary["total_violations"] == 2

    def test_json_clean_file(self, runner: CliRunner, clean_file: Path) -> None:
        result = runner.invoke(main, ["check", str(clean_file), "--output", "json"])
        assert result.exit_code == 0
        data = json.loads(result.output)
        assert data["violations"] == []
        assert data["summary"]["total_violations"] == 0

    def test_json_omits_benchmark_by_default(
        self, runner: CliRunner, dirty_file: Path
    ) -> None:
        result = runner.invoke(main, ["check", str(dirty_file), "--output", "json"])
        data = json.loads(result.output)
        assert "benchmark" not in data


# --------------------------------------------------------------------------- #
# `check` command — benchmark flag
# --------------------------------------------------------------------------- #


class TestBenchmarkFlag:
    def test_benchmark_text_includes_metric(
        self, runner: CliRunner, dirty_file: Path
    ) -> None:
        result = runner.invoke(
            main, ["check", str(dirty_file), "--benchmark"]
        )
        assert "LOC in" in result.output
        assert "LOC/sec" in result.output
        assert "seconds" in result.output

    def test_benchmark_json_block(
        self, runner: CliRunner, dirty_file: Path
    ) -> None:
        result = runner.invoke(
            main, ["check", str(dirty_file), "--output", "json", "--benchmark"]
        )
        data = json.loads(result.output)
        assert "benchmark" in data
        bench = data["benchmark"]
        assert bench["total_loc"] > 0
        assert bench["elapsed_seconds"] >= 0
        assert isinstance(bench["loc_per_second"], (int, float))

    def test_no_benchmark_without_flag(
        self, runner: CliRunner, dirty_file: Path
    ) -> None:
        result = runner.invoke(main, ["check", str(dirty_file)])
        assert "LOC/sec" not in result.output


# --------------------------------------------------------------------------- #
# Exit codes
# --------------------------------------------------------------------------- #


class TestExitCodes:
    def test_exit_zero_when_clean(self, runner: CliRunner, clean_file: Path) -> None:
        result = runner.invoke(main, ["check", str(clean_file)])
        assert result.exit_code == 0

    def test_exit_nonzero_when_violations(
        self, runner: CliRunner, dirty_file: Path
    ) -> None:
        result = runner.invoke(main, ["check", str(dirty_file)])
        assert result.exit_code == 1

    def test_exit_nonzero_persists_with_json(
        self, runner: CliRunner, dirty_file: Path
    ) -> None:
        result = runner.invoke(
            main, ["check", str(dirty_file), "--output", "json"]
        )
        assert result.exit_code == 1


# --------------------------------------------------------------------------- #
# Integration — full pipeline
# --------------------------------------------------------------------------- #


class TestIntegration:
    def test_all_three_rules_fire_for_complex_file(
        self, runner: CliRunner, tmp_path: Path
    ) -> None:
        # A function that triggers MUT001, CMP001, and CPX001 at once.
        src = textwrap.dedent(
            """
            def big(x=[], y={}):
                if a:
                    if b:
                        if c:
                            if d:
                                if e:
                                    if f:
                                        if g:
                                            if h:
                                                if i:
                                                    if j:
                                                        pass
                return [[[c for c in r] for r in g] for g in t]
            """
        ).lstrip()
        path = _write(tmp_path, "huge.py", src)
        result = runner.invoke(main, ["check", str(path), "--output", "json"])
        data = json.loads(result.output)
        rule_ids = {v["rule_id"] for v in data["violations"]}
        assert {"MUT001", "CMP001", "CPX001"}.issubset(rule_ids)

    def test_unparseable_file_skipped(
        self, runner: CliRunner, tmp_path: Path
    ) -> None:
        bad = _write(tmp_path, "bad.py", "def (\n")
        good = _write(tmp_path, "good.py", "x = 1\n")
        result = runner.invoke(
            main, ["check", str(tmp_path), "--output", "json"]
        )
        assert result.exit_code == 0  # no violations from readable files
        data = json.loads(result.output)
        assert data["summary"]["files_errored"] == 1
