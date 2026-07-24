"""Gives a student whose code fails to build one automatic, disclosed shot at a minor fix.

WHAT THIS FILE IS
Before any masking happens, this looks at each student whose build failed (a `.sln` is present but
`test.out` isn't) and — if the compiler errors look fixable — asks a cheap, small model for a minimal
patch (syntax-level fixes, wrong method signatures, type mismatches; NEVER a change to what the
program actually does), applies it in a SCRATCH COPY of the student's folder, and re-runs the
existing `scripts/testOne.sh` unchanged. If that now builds and passes tests, the fixed evidence
becomes this student's evidence for every later stage — always disclosed, never silently accepted.

THE REAL, SYNCED STUDENT FOLDER IS NEVER WRITTEN TO. Every fix happens in a throwaway copy under
`.agent-work/`, so the original submission (proof of what actually didn't compile) stays intact.

WHY THIS DOESN'T GO THROUGH mask.py/leak_check.py
This step needs a real git checkout to build at all (testOne.sh's own commit-count check needs
`.git`), so it can't run against a pseudonym-only masked copy. It uses its OWN, narrower safeguard
instead — see scrub_path() below — because full pseudonymization isn't possible here.

MAIN PIECES
  extract_errors()    pull "error CS####:" lines out of a build.err file.
  scrub_path()        replace the real folder name in error text with a neutral placeholder.
  request_fix()       ask the cheap/small model for one file's corrected content.
  try_autofix()       the whole per-student flow: copy, fix, rebuild, report.
"""

import re
import shutil
import subprocess

import anthropic

AUTOFIX_MODEL = "claude-haiku-4-5"
MAX_SOURCE_LINES = 400  # skip a broken file this big — not a "minor" fix anymore

# A dotnet compiler error line, e.g. "Lists.cs(42,10): error CS1002: ; expected".
CS_ERROR_RE = re.compile(r"^(.+?)\((\d+),(\d+)\): error (CS\d+): (.+)$", re.MULTILINE)

SYSTEM_PROMPT = """You fix ONLY compile errors in a student's C# file — a minimal, mechanical patch.
Allowed: missing semicolons/braces/using-statements, wrong method signatures, type mismatches, other
syntax-level or declaration-level errors. NOT allowed: changing what the program actually does —
never alter algorithm logic, control flow, or method bodies beyond what's strictly needed to make the
listed compiler errors go away. If you cannot fix the listed errors with a minimal change, respond
with exactly the single line NO_FIX_POSSIBLE and nothing else. Otherwise respond with ONLY the
corrected file's full content — no markdown fences, no explanation, nothing else."""


def scrub_path(text, real_folder_name):
    """Replace the real student folder name in build-error text with a neutral placeholder.

    This is a NARROWER, separate safeguard from mask.py's full pseudonym masking — this step needs a
    real git checkout to build at all, so it can't go through the full mask/leak-check pipeline.
    Scrubbing just the folder-name path keeps this narrow, disclosed exception as small as possible.

    text              the error text to scrub (a compiler error line).
    real_folder_name  the student's real folder name (e.g. "DoeJane").
    Returns: the same text with every occurrence of the real folder name replaced.
    """
    return text.replace(real_folder_name, "<student>")


def extract_errors(build_err_text):
    """Pull out only the "error CS####:" lines from a build.err file's text.

    build_err_text  the raw text of build.err.
    Returns: a list of (file, line, column, code, message) tuples, one per compiler error.
    """
    return [m.groups() for m in CS_ERROR_RE.finditer(build_err_text)]


def _files_with_errors(errors):
    """Get the distinct source filenames mentioned in a list of extracted compiler errors."""
    seen = []
    for file, *_rest in errors:
        name = file.strip()
        if name not in seen:
            seen.append(name)
    return seen


def request_fix(client, scrubbed_errors, filename, source_text, model=AUTOFIX_MODEL):
    """Ask the cheap/small model for a minimal fix to one broken file.

    client            an anthropic.Anthropic() client.
    scrubbed_errors    the compiler error lines for this file, with the real folder name scrubbed.
    filename           the broken file's name (e.g. "Lists.cs") — shown to the model for context.
    source_text        the broken file's current content.
    model              which (cheap) Claude model to use — deliberately not the grading model.
    Returns: the corrected file content (a string), or None if the model reports it can't fix it.
    """
    user_prompt = (
        f"File: {filename}\n\nCompiler errors:\n" + "\n".join(scrubbed_errors)
        + f"\n\nCurrent file content:\n{source_text}"
    )
    resp = client.messages.create(
        model=model,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )
    text = resp.content[0].text.strip()
    if text == "NO_FIX_POSSIBLE" or not text:
        return None
    return text


def try_autofix(student_dir, work_dir, test_one_script, bash_exe, model=AUTOFIX_MODEL, client=None):
    """Attempt one minor auto-fix + rebuild for one student whose code failed to compile.

    Copies the student's whole folder (including `.git` — testOne.sh needs it for its own
    commit-count check) into work_dir, so the REAL synced clone is never written to. Extracts
    compiler errors from build.err (present on disk exactly when the last build failed —
    scripts/testOne.sh only deletes build.* on a SUCCESSFUL build), attempts a fix per broken file
    (skipping any file over MAX_SOURCE_LINES), writes fixes into the scratch copy only, then re-runs
    the EXISTING testOne.sh against the scratch copy unchanged.

    student_dir       the student's real folder (never modified by this function).
    work_dir          a fresh scratch directory to build the copy in (any pre-existing contents are
                       replaced).
    test_one_script   path to scripts/testOne.sh (or runOne.sh for console weeks).
    bash_exe          which bash to run it with (must be dotnet-capable — see app.resolve_bash).
    model             the cheap/small model to use for the fix.
    client            an anthropic.Anthropic() client (created if not given).
    Returns: {"fixed": bool, "test_out": Path or None, "description": str or None} — description is
             a short, factual sentence for disclosure in the TA-facing notes; it is ALWAYS shown to
             the TA when fixed is True, regardless of what the resulting grade turns out to be.
    """
    build_err = student_dir / "build.err"
    has_sln = any(student_dir.glob("*.sln"))
    already_has_evidence = (student_dir / "test.out").exists() or (student_dir / "run.out").exists()
    if not has_sln or already_has_evidence or not build_err.exists():
        return {"fixed": False, "test_out": None, "description": None}   # nothing to attempt

    errors = extract_errors(build_err.read_text(encoding="utf-8", errors="replace"))
    if not errors:
        return {"fixed": False, "test_out": None, "description": None}

    broken_files = _files_with_errors(errors)
    shutil.rmtree(work_dir, ignore_errors=True)
    work_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(student_dir, work_dir)   # includes .git — testOne.sh needs it

    client = client or anthropic.Anthropic()
    fixed_files = []
    for filename in broken_files:
        source_path = work_dir / filename
        if not source_path.exists():
            continue
        source_text = source_path.read_text(encoding="utf-8", errors="replace")
        if source_text.count("\n") > MAX_SOURCE_LINES:
            continue   # too big to call this a "minor" fix
        file_errors = [
            scrub_path(f"{f}({ln},{col}): error {code}: {msg}", student_dir.name)
            for f, ln, col, code, msg in errors if f.strip() == filename
        ]
        fixed_text = request_fix(client, file_errors, filename, source_text, model)
        if fixed_text:
            source_path.write_text(fixed_text, encoding="utf-8")
            fixed_files.append(filename)

    if not fixed_files:
        shutil.rmtree(work_dir, ignore_errors=True)
        return {"fixed": False, "test_out": None, "description": None}

    # Clear the stale failure markers so testOne.sh's own logic (skip if test.out already exists,
    # else build) runs a genuine fresh attempt against the patched files.
    for stale in ("build.out", "build.err", "test.err"):
        (work_dir / stale).unlink(missing_ok=True)

    # testOne.sh does `cd ${dir}` where dir is relative to its cwd — passing just the folder's own
    # name, with cwd set to its parent, satisfies that without needing an absolute-path special case.
    subprocess.run(
        [bash_exe, str(test_one_script), work_dir.name], cwd=str(work_dir.parent), check=False,
    )

    test_out = work_dir / "test.out"
    if not test_out.exists():
        test_out = work_dir / "run.out"
    if test_out.exists():
        return {
            "fixed": True,
            "test_out": test_out,
            "description": (
                "AI auto-fixed a build error in " + ", ".join(fixed_files) + " so the code could be "
                "graded (syntax-level fix only, no logic changes). Please let the student know their "
                "original submission did not compile."
            ),
        }
    shutil.rmtree(work_dir, ignore_errors=True)
    return {"fixed": False, "test_out": None, "description": None}
