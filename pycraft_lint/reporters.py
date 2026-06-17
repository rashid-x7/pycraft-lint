"""Output renderers for pycraft-lint run results.

Two renderers are provided:

* :func:`render_json` — machine-readable JSON (one object with a
  ``violations`` array and run metadata).
* :func:`render_rich` — a human-friendly console report using
  :mod:`rich`, grouping violations by file and color-coding severities.

Both are pure functions over a :class:`~pycraft_lint.core.RunResult`
plus optional benchmark data, returning a string (so they are easy to
test with click's ``CliRunner`` without depending on a live terminal).
"""

from __future__ import annotations

import io
import json
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .core import RunResult
from .rules import Severity, Violation

__all__ = ["render_json", "render_rich", "Benchmark"]


class Benchmark:
    """Timing/throughput data collected when ``--benchmark`` is set."""

    __slots__ = ("total_loc", "elapsed_seconds")

    def __init__(self, total_loc: int, elapsed_seconds: float) -> None:
        self.total_loc = total_loc
        self.elapsed_seconds = elapsed_seconds

    @property
    def loc_per_second(self) -> float:
        if self.elapsed_seconds <= 0:
            return 0.0
        return self.total_loc / self.elapsed_seconds


# --------------------------------------------------------------------------- #
# Severity styling
# --------------------------------------------------------------------------- #

#: Maps a severity constant to a rich style string.
_SEVERITY_STYLES = {
    Severity.ERROR: "bold red",
    Severity.WARNING: "yellow",
    Severity.INFO: "cyan",
}


def _severity_style(severity: str) -> str:
    """Return the rich style for ``severity`` (defaults to white)."""
    return _SEVERITY_STYLES.get(severity, "white")


# --------------------------------------------------------------------------- #
# JSON reporter
# --------------------------------------------------------------------------- #


def _violation_to_dict(v: Violation) -> dict:
    return {
        "file": str(v.file_path).replace("\\", "/"),
        "line": v.line_number,
        "col": v.col_offset,
        "rule_id": v.rule_id,
        "severity": v.severity,
        "message": v.message,
    }


def render_json(result: RunResult, benchmark: Optional[Benchmark] = None) -> str:
    """Return a JSON string describing the run and every violation."""
    payload = {
        "summary": {
            "files_checked": result.files_checked,
            "files_errored": len(result.files_errored),
            "total_violations": len(result.violations),
            "total_loc": result.total_loc,
        },
        "violations": [_violation_to_dict(v) for v in result.violations],
        "files_errored": list(result.files_errored),
    }
    if benchmark is not None:
        payload["benchmark"] = {
            "total_loc": benchmark.total_loc,
            "elapsed_seconds": round(benchmark.elapsed_seconds, 4),
            "loc_per_second": round(benchmark.loc_per_second, 2),
        }
    return json.dumps(payload, indent=2, ensure_ascii=False)


# --------------------------------------------------------------------------- #
# Rich (human-readable) reporter
# --------------------------------------------------------------------------- #


def render_rich(
    result: RunResult,
    benchmark: Optional[Benchmark] = None,
    *,
    width: Optional[int] = None,
) -> str:
    """Return the human-readable report as a string (no live terminal).

    ``width`` is forwarded to the :class:`rich.console.Console` so tests
    can produce deterministic output regardless of the host terminal.

    The console writes to an in-memory buffer rather than stdout, so the
    rendered text is captured cleanly without depending on a live TTY.
    """
    buffer = io.StringIO()
    console = Console(
        file=buffer,
        width=width if width is not None else 100,
        force_terminal=False,
        color_system=None,
        highlight=False,
        soft_wrap=False,
    )

    # Header
    console.print(
        Text.from_markup(
            f"[bold]pycraft-lint[/bold]  "
            f"checked {result.files_checked} file(s)"
        )
    )

    if not result.violations:
        console.print(
            Text.from_markup("[green]No violations found.[/green]")
        )
    else:
        _render_violation_groups(console, result)

    if result.files_errored:
        console.print()
        console.print(
            Text.from_markup(
                f"[red]Skipped {len(result.files_errored)} file(s) "
                f"that could not be parsed:[/red]"
            )
        )
        for f in result.files_errored:
            console.print(Text(f"  - {f}"))

    if benchmark is not None:
        console.print()
        loc_per_sec = benchmark.loc_per_second
        console.print(
            Text.from_markup(
                f"[dim]Processed {benchmark.total_loc} LOC in "
                f"{benchmark.elapsed_seconds:.2f} seconds "
                f"({loc_per_sec:.0f} LOC/sec)[/dim]"
            )
        )

    return buffer.getvalue()


def _render_violation_groups(console: Console, result: RunResult) -> None:
    """Render one table per file, grouped by file path."""
    by_file: dict[str, list[Violation]] = {}
    for v in result.violations:
        by_file.setdefault(str(v.file_path), []).append(v)

    for file_path in sorted(by_file):
        table = Table(
            title=str(file_path),
            title_style="bold cyan",
            show_lines=False,
            box=None,
            pad_edge=False,
        )
        table.add_column("Line", justify="right", style="dim", width=5)
        table.add_column("Col", justify="right", style="dim", width=4)
        table.add_column("Rule", style="bold", width=8)
        table.add_column("Sev", width=7)
        table.add_column("Message", overflow="fold")

        for v in by_file[file_path]:
            table.add_row(
                str(v.line_number),
                str(v.col_offset),
                v.rule_id,
                Text(v.severity, style=_severity_style(v.severity)),
                v.message,
            )
        console.print(table)
        console.print()
