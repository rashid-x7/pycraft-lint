"""Command-line interface for pycraft-lint, built on click.

Usage::

    py -m pycraft_lint check <path> [--output json] [--benchmark]
"""

from __future__ import annotations

import sys
import time

import click

from . import __version__
from .core import Runner
from .reporters import Benchmark, render_json, render_rich


@click.group(invoke_without_command=True)
@click.version_option(version=__version__, prog_name="pycraft-lint")
@click.pass_context
def main(ctx: click.Context) -> None:
    """pycraft-lint: a minimal static analyzer for Python code."""
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


@main.command()
@click.argument(
    "path",
    type=click.Path(exists=True, file_okay=True, dir_okay=True, readable=True),
)
@click.option(
    "--output",
    "output_format",
    type=click.Choice(["text", "json"], case_sensitive=False),
    default="text",
    show_default=True,
    help="Output format: human-readable 'text' (rich) or structured 'json'.",
)
@click.option(
    "--benchmark",
    is_flag=True,
    default=False,
    help="Print LOC processed, elapsed time, and throughput.",
)
def check(path: str, output_format: str, benchmark: bool) -> None:
    """Run static analysis on PATH (a file or directory)."""
    runner = Runner()

    start = time.perf_counter()
    result = runner.run(path)
    elapsed = time.perf_counter() - start

    bench = Benchmark(result.total_loc, elapsed) if benchmark else None

    if output_format.lower() == "json":
        click.echo(render_json(result, benchmark=bench))
    else:
        click.echo(render_rich(result, benchmark=bench))

    # Non-zero exit only when violations were found, so the tool composes
    # well with CI gates and pre-commit hooks.
    sys.exit(1 if result.violations else 0)


if __name__ == "__main__":
    main()
