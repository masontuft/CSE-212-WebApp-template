"""The FERPA hard gate: scans masked student files for anything that could identify a real student.

WHAT THIS FILE IS
After mask.py builds the masked working copy, this scans every file in it for real names, email
addresses, and leftover version-control metadata — the things masking is supposed to have removed. If
anything is found, the whole grading run STOPS before a single byte reaches Claude. This is a hard
gate, unlike injection_scan.py's soft flag: a match here is treated as a bug in masking itself, not
something to grade around.

MAIN PIECES
  name_fragments()    break each roster folder name into name-like pieces to search for.
  scan_text()         check one block of text against those pieces + email/git patterns.
  scan_masked_dir()   run scan_text() over every file under the masked/ folder.
"""

import re

# A generic email address (institutional or otherwise) — a masked file should never contain one.
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Signs that a real git remote/repo reference slipped through (shouldn't happen — mask.py only ever
# copies specific named files, never .git — but this is checked anyway as defense-in-depth).
GIT_REMOTE_RE = re.compile(r"git@github\.com:|github\.com/[\w.-]+/[\w.-]+")


def name_fragments(roster):
    """Break each roster folder name into individual name-like fragments to search for.

    "DoeJane" -> {"DoeJane", "Doe", "Jane"}; "Hunter_Anderson" -> {"Hunter_Anderson", "Hunter",
    "Anderson"}. Splitting catches a real name appearing on its own, not just the whole folder name.
    Fragments shorter than 3 letters are skipped — they'd match too many unrelated words.
    A GitHub value of "none" (case-insensitive) is a missing-username placeholder,
    not an identifier. Folder names and their fragments are still checked normally.

    roster  the ordered roster list ([{"folder", "github"}, ...]).
    Returns: a sorted list of distinct fragments, longest first (so a scan reports the most specific
             match first).
    """
    frags = set()
    for student in roster:
        folder = student["folder"]
        github = student.get("github", "").strip()
        frags.add(folder)
        # Match the dashboard's exact placeholder rule, without ignoring real
        # handles containing "none" or filtering any student's name fragments.
        if github and github.casefold() != "none":
            frags.add(github)
        # Split "DoeJane" into "Doe"/"Jane" at each internal capital letter.
        frags.update(p for p in re.findall(r"[A-Z][a-z]*", folder) if len(p) >= 3)
        # Split "Hunter_Anderson" on underscores too.
        frags.update(p for p in folder.split("_") if len(p) >= 3)
    return sorted((f for f in frags if f), key=len, reverse=True)


def scan_text(text, roster_fragments):
    """Scan one block of text for real names, emails, or GitHub/VCS references.

    text               the text to check (one masked file's content).
    roster_fragments   fragments from name_fragments() — matched as whole words only, so "Lee"
                       doesn't falsely match inside an unrelated word like "Fleet".
    Returns: a list of matched strings (empty if the text is clean).
    """
    findings = []
    for frag in roster_fragments:
        if re.search(r"\b" + re.escape(frag) + r"\b", text):
            findings.append(frag)
    findings.extend(m.group(0) for m in EMAIL_RE.finditer(text))
    findings.extend(m.group(0) for m in GIT_REMOTE_RE.finditer(text))
    return findings


def scan_masked_dir(masked_root, roster):
    """The hard gate: scan every file under masked_root for identifying information.

    masked_root  the masked/ folder mask.py built.
    roster       the ordered roster list (source of real names to search for).
    Returns: a list of {"file": str, "matches": [str, ...]} — empty list means clean, safe to grade.
    """
    fragments = name_fragments(roster)
    findings = []
    for path in masked_root.rglob("*"):
        if not path.is_file():
            if path.name == ".git":
                findings.append({"file": str(path), "matches": ["unexpected .git metadata in masked copy"]})
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        matches = scan_text(text, fragments)
        if matches:
            findings.append({"file": str(path.relative_to(masked_root)), "matches": matches})
    return findings
