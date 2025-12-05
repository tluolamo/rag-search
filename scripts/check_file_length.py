#!/usr/bin/env python3
"""Check Python files for maximum line count."""

import sys
from pathlib import Path

MAX_LINES = 500
EXCLUDE_DIRS = {".venv", "venv", "__pycache__", ".git", ".ruff_cache", "node_modules", "rag_search.egg-info"}


def check_file_length(file_path: Path, max_lines: int) -> tuple[bool, int]:
    """Check if file exceeds max lines. Returns (is_valid, line_count)."""
    with file_path.open(encoding="utf-8") as f:
        lines = sum(1 for _ in f)
    return lines <= max_lines, lines


def _collect_violations(root: Path, max_lines: int) -> list[tuple[Path, int]]:
    """Collect all files exceeding max lines."""
    violations = []
    for py_file in root.rglob("*.py"):
        if any(excluded in py_file.parts for excluded in EXCLUDE_DIRS):
            continue
        is_valid, line_count = check_file_length(py_file, max_lines)
        if not is_valid:
            violations.append((py_file.relative_to(root), line_count))
    return violations


def _print_violations(violations: list[tuple[Path, int]], max_lines: int) -> None:
    """Print violation report."""
    print(f"❌ Found {len(violations)} file(s) exceeding {max_lines} lines:\n")  # noqa: T201
    for path, lines in sorted(violations, key=lambda x: x[1], reverse=True):
        print(f"  {path}: {lines} lines (exceeds by {lines - max_lines})")  # noqa: T201


def main() -> None:
    """Check all Python files for line count violations."""
    root = Path(__file__).parent.parent
    violations = _collect_violations(root, MAX_LINES)

    if violations:
        _print_violations(violations, MAX_LINES)
        sys.exit(1)
    print(f"✅ All Python files are under {MAX_LINES} lines")  # noqa: T201
    sys.exit(0)


if __name__ == "__main__":
    main()
