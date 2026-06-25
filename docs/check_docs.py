"""Documentation coverage checker — flags Python files/functions/classes missing a docstring.

Run it from the repo root:   python docs/check_docs.py

It AUTO-DISCOVERS every Python file in the repo (skipping virtualenvs, caches, and .NET build
folders), then prints any function/class with no docstring and any file with no top-of-file header.
Exit code is 0 when everything is documented, 1 otherwise — so a git hook or CI can gate on it.

Because it finds files itself, any NEW .py you add is checked automatically — there's no list to
keep up to date. This is a small helper, not part of the app. It only checks Python (the JS and bash
files are reviewed by eye + their own syntax checks). See docs/DOCS_STYLE.md for what "documented"
means.
"""

import ast
import sys
from pathlib import Path

# Folders that never hold our source code: virtualenvs, Python caches, .NET build output, the temp
# dir the app uses for CR-stripped script copies, and git's own data.
SKIP_DIRS = {".venv", "__pycache__", ".git", "bin", "obj", ".runtmp"}


def discover_python_files():
    """Find every Python file we expect to be documented.

    Walks the whole repo from the current directory (run this from the repo root) and drops anything
    inside a build/cache folder listed in SKIP_DIRS.

    Returns: a sorted list of repo-root-relative path strings (sorted so the output is stable).
    """
    files = []
    for path in Path(".").rglob("*.py"):
        # Skip if any part of the path is a build/cache folder (e.g. .venv/…, app/obj/…).
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        files.append(path.as_posix())
    return sorted(files)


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
    """Check every discovered Python file and print the results. Exit 0 if all documented, else 1."""
    targets = discover_python_files()
    all_problems = []
    for path in targets:
        all_problems.extend(check_file(path))

    if all_problems:
        print("Documentation gaps found:")
        for p in all_problems:
            print("  -", p)
        return 1

    print(f"All documented - {len(targets)} Python files, every function has a docstring.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
