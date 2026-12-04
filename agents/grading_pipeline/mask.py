"""Copies only what's needed from real student folders into pseudonym-labeled scratch folders.

WHAT THIS FILE IS
The FERPA de-identification gate. Before ANY of a student's work reaches Claude, this replaces their
real folder name with a pseudonym ("student-001", "student-002", ...) and copies across only the
specific files grading actually needs — never the whole cloned repo, never the `.sln`, never
anything beyond the evidence file and the specific files a rubric criterion names.

WHY IT'S SEPARATE FROM autofix.py's copying
autofix.py copies a WHOLE student folder (including `.git`) into its own scratch dir so it can
rebuild with `dotnet` — that step needs a real git checkout and runs BEFORE this one, on real
(unmasked) folders, with its own narrower safeguard (see autofix.py's `scrub_path`). This file is the
real, full masking gate that runs after auto-fixing and before anything is sent to Claude for
grading.

MAIN PIECES
  assign_pseudonyms()  turn the ordered roster into a pseudonym map.
  files_to_copy()      work out which filenames this week's judgment criteria need.
  mask_section()       do the actual copying + write the PRIVATE pseudonym map.
  read_masked_files()  read one pseudonym's masked files back in, for the prompt builder.
"""

import json
import shutil

import docx  # python-docx — only used to pull plain text out of .docx response documents


def assign_pseudonyms(roster):
    """Assign student-NNN pseudonyms in roster-CSV order (not alphabetical).

    Roster order carries no more information than the roster file already does, so numbering
    students by their position in that file doesn't leak anything an alphabetized list wouldn't.

    roster  the ordered list from roster.read_roster().
    Returns: {"student-001": {"folder": str, "github": str}, ...} in the same order as the roster.
    """
    return {f"student-{i:03d}": student for i, student in enumerate(roster, start=1)}


def files_to_copy(rubric):
    """Work out which filenames need to be copied for this week's judgment-based grading.

    "test"-type criteria are scored deterministically from the evidence file alone (always copied
    separately — see mask_section), so only "quality"/"written"/"manual" criteria's named files —
    plus the week's response document, if any — need to be masked and sent to Claude.

    rubric  the week's rubric dict (or None).
    Returns: a set of filenames, e.g. {"Lists.cs", "01-prove_response.docx"}.
    """
    names = set()
    for crit in (rubric or {}).get("criteria", []):
        if crit.get("type") in ("quality", "written", "manual") and crit.get("file"):
            names.add(crit["file"])
    response_doc = (rubric or {}).get("responseDoc")
    if response_doc:
        names.add(response_doc)
    return names


def _extract_text(src_path):
    """Read one source file as plain text, however it's actually stored.

    A `.docx` is a zip of XML, not plain text — copying it raw would (a) give Claude unreadable
    binary instead of the student's actual words, and (b) risk carrying the file's embedded author
    metadata (docx documents often store a "creator"/"last modified by" name in their properties)
    straight past the leak check, which only scans plain text. So a `.docx` is converted to its
    visible paragraph text here — nothing else in the file ever leaves this function.

    src_path  the file to read (a Path).
    Returns: the file's plain text content (a string).
    """
    if src_path.suffix.lower() == ".docx":
        document = docx.Document(str(src_path))
        return "\n".join(p.text for p in document.paragraphs)
    return src_path.read_text(encoding="utf-8", errors="replace")


def mask_section(section_folder, mapping, rubric, work_root, evidence_name, overrides=None):
    """Build the masked working copy for one section. This is the FERPA gate.

    Only students with a `.sln` in their real folder get masked at all — a student who submitted
    nothing is handled entirely by the deterministic hard-rule path (deterministic_score.py) and
    never needs Claude to see anything about them.

    section_folder  the real section folder (grading/<prefix>-prove-<NN>-<slug>/).
    mapping         {pseudonym: {"folder", "github"}} from assign_pseudonyms().
    rubric          the week's rubric dict.
    work_root       this section's scratch root (.agent-work/<section>/) — masked/ goes under it.
    evidence_name   "test.out" or "run.out", depending on the week's verification style.
    overrides       optional {real folder name: Path} — use THIS evidence file instead of the real
                    one (set by autofix.py when a build was auto-fixed in its own scratch copy, so
                    masking picks up the FIXED test.out, not the missing original).
    Returns: the Path to work_root/masked/.
    """
    overrides = overrides or {}
    to_copy = files_to_copy(rubric)
    masked_root = work_root / "masked"
    masked_root.mkdir(parents=True, exist_ok=True)

    for pseudonym, student in mapping.items():
        real_dir = section_folder / student["folder"]
        if not any(real_dir.glob("*.sln")):
            continue                                    # no submission — never masked, never sent
        dest = masked_root / pseudonym
        dest.mkdir(parents=True, exist_ok=True)

        evidence_src = overrides.get(student["folder"]) or (real_dir / evidence_name)
        if evidence_src.exists():
            shutil.copy2(evidence_src, dest / evidence_name)

        for fname in to_copy:
            src = real_dir / fname
            if not src.exists():
                continue
            if src.suffix.lower() == ".docx":
                # Write the EXTRACTED TEXT under a .txt name — never the original binary (see
                # _extract_text's docstring for why: unreadable to Claude, and a metadata risk).
                (dest / f"{src.stem}.txt").write_text(_extract_text(src), encoding="utf-8")
            else:
                shutil.copy2(src, dest / fname)

        # Final projects span nested projects. Exclude generated files and links.
        for pattern in rubric.get("evidencePatterns", []):
            for src in real_dir.glob(pattern):
                relative = src.relative_to(real_dir)
                if any(part in {"bin", "obj", ".git"} for part in relative.parts):
                    continue
                # Check links inside the submission, allowing OS-level aliases
                # such as macOS /var pointing to /private/var.
                submission_paths = [real_dir / p for p in [relative, *relative.parents]]
                if not src.is_file() or any(p.is_symlink() for p in submission_paths):
                    continue
                target = dest / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)

    # The PRIVATE map: pseudonym -> real identity. NEVER inside masked/, NEVER sent to Claude, and
    # deleted (by __main__.py) once assemble.py has unmasked the final scores.
    (work_root / "pseudonym-map.json").write_text(json.dumps(mapping, indent=2), encoding="utf-8")
    return masked_root


def read_masked_files(student_masked_dir):
    """Read every file in one pseudonym's masked folder into {filename: text}.

    student_masked_dir  masked/<pseudonym>/ for one student (may not exist, if they had no `.sln`).
    Returns: {filename: text}. Empty dict if the folder doesn't exist or holds no files.
    """
    if not student_masked_dir.is_dir():
        return {}
    out = {}
    for f in sorted(student_masked_dir.rglob("*")):
        if f.is_file():
            out[f.relative_to(student_masked_dir).as_posix()] = f.read_text(encoding="utf-8", errors="replace")
    return out
