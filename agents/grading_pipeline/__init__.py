"""Makes the AI grading agent's stages a package, and wires up its two shared imports.

WHAT THIS FILE IS
This runs once, the first time anything under agents.grading_pipeline is imported. Its only job is
to put the app/ folder on sys.path, so every stage module in this package can do a plain
`import grading_core` (the shared, Flask-free test-scoring logic from app/grading_core.py) or
`import app as dashboard` (the Flask app's config/path helpers — importing it just runs its
`@app.route(...)` decorators harmlessly; no web server starts unless app.py's own
`if __name__ == "__main__":` block runs, which it never does here).

WHY THIS FILE EXISTS
agents/ and app/ are sibling folders, not one Python package — there's no normal import path from
one to the other. Rather than duplicate app.py's config/path-resolution helpers here (and risk the
two copies quietly drifting apart), this adds app/ to sys.path once so the pipeline can import the
real thing.
"""

import sys
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parents[2] / "app"
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))
