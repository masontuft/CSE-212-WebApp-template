"""Reads a section's roster CSV into an ORDERED list of students (folder name + GitHub username).

WHAT THIS FILE IS
A roster CSV lists one student per line as `FolderName,githubusername`, with NO header row (see
docs/GLOSSARY.md "Roster"). This mirrors app.py's `load_roster_github()` exactly, so the dashboard
and the grading agent never read the same file two different ways.

WHY IT'S SEPARATE FROM app.py's load_roster_github()
That function returns a dict keyed by folder name, which loses the roster's original line order. The
masking step (mask.py) needs the ORDER students appear in the roster, so pseudonym numbering
("student-001", "student-002", ...) is stable and reproducible run to run. So this returns an ordered
list instead of a dict.
"""

import csv


def read_roster(path):
    """Read a roster CSV into an ordered list of students.

    The CSV has no header — each line is `FolderName,githubusername`. A line with fewer than two
    columns, or a blank folder name, is skipped — exactly like app.py's load_roster_github().

    path  the roster CSV file (a Path).
    Returns: [{"folder": str, "github": str}, ...] in the same order as the file. Empty list if the
             file doesn't exist or can't be read.
    """
    students = []
    try:
        with open(path, encoding="utf-8-sig", newline="") as fh:
            for row in csv.reader(fh):
                if len(row) >= 2 and row[0].strip():
                    students.append({"folder": row[0].strip(), "github": row[1].strip()})
    except OSError:
        pass
    return students
