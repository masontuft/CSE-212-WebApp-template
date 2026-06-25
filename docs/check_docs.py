"""Documentation coverage checker — flags Python functions/classes missing a docstring.

Run it from the repo root:   python docs/check_docs.py
It prints any function or class that has no docstring, and any checked .py file with no top-of-file
header. Exit code is 0 when everything is documented, 1 otherwise — so it can gate a commit later.

This is a small helper, not part of the app. It only checks Python (the JS and bash files are checked
by eye + their own syntax checks). See docs/DOCS_STYLE.md for what "documented" means.
"""

import ast
import sys
from pathlib import Path

# The Python files we expect to be fully documented.
TARGETS = ["app/app.py", "app/jobs.py"]


def check_file(path):
    """Check one Python file. Returns a list of human-readable problems (empty = all good)."""
    problems = []
    src = Path(path).read_text(encoding="utf-8")
    tree = ast.parse(src)

    # 1. The file itself should start with a module docstring (its header).
    if not ast.get_docstring(tree):
        problems.append(f"{path}: file is missing a top-of-file header (module docstring)")

    # 2. Every function and class should have a docstring.
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if not ast.get_docstring(node):
                problems.append(f"{path}:{node.lineno}: '{node.name}' has no docstring")
    return problems


def main():
    """Check every target file and print the results. Exit 0 if all documented, else 1."""
    all_problems = []
    for path in TARGETS:
        if Path(path).exists():
            all_problems.extend(check_file(path))
        else:
            all_problems.append(f"{path}: file not found")

    if all_problems:
        print("Documentation gaps found:")
        for p in all_problems:
            print("  -", p)
        return 1

    print(f"All documented - {len(TARGETS)} Python files, every function has a docstring.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
