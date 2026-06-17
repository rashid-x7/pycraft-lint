# pycraft-lint

A lightweight, custom static analysis tool built from scratch in Python. It parses the Abstract Syntax Tree (AST) of Python files to catch structural violations, anti-patterns, and complexity issues that standard linters might gloss over.

No bloated dependencies—just pure Python AST analysis wrapped in a clean CLI.

---

## Features & Rules Checked

The engine scans your source code against custom rule metrics designed to keep codebases production-ready:

* MUT001 (Immutability Violation): Catches instances where mutable default arguments (like [] or {}) are used in function definitions, preventing dangerous state-sharing bugs.
* CMP001 (Comparison Simplification): Flags redundant or messy boolean comparisons (e.g., if variable == True:) and enforces clean Pythonic syntax.
* CPX001 (Cyclomatic Complexity): Evaluates code branch depth (loops, conditionals, nested structures) to flag high-maintenance, over-engineered functions before they become technical debt.

![Sample CLI output showing MUT001, CMP001, and CPX001 violations](docs/screenshot.png)

---

## Getting Started

### Installation
Clone the repository, then install in editable mode (requires Python 3.10+):
pip install -e .

### Running the Scanner
After installing, you can use the CLI directly from any terminal window:

pycraft-lint check pycraft_lint

Or invoke it directly as a Python module without installing it:

py -m pycraft_lint check examples/bad_code.py

### Running Tests
The project includes a robust suite of unit tests to validate the AST rules against edge cases. Run them using pytest:

py -m pytest tests/

---

## Verification & Reports

- Visual Terminal Output: See the CLI Screenshot at docs/screenshot.png for the full color-coded rule violations layout.
- Dogfood Benchmark: See docs/self-review.txt for LOC/sec metrics and violations found when running this tool against intentional anti-patterns in examples/bad_code.py.