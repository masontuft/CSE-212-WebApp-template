# How we write documentation in this project

This project is maintained by junior developers. Our #1 rule: **a newcomer should understand any
file or function without asking anyone.** Write for a person who knows a little Python/JavaScript but
has never seen this codebase and doesn't know the course it grades.

If you ever have to choose between "clever and short" and "plain and a bit longer", choose **plain**.

---

## 1. Every file starts with a header

The first thing in every code file is a short header that answers three questions in plain words:

1. **What is this file?** (one sentence)
2. **Why does it exist / when does it run?**
3. **What are the main things inside it?**

```python
"""Reads the grading folders and figures out each student's status.

This is the "brain" the dashboard asks whenever you pick a week and a section. It does NOT run
any student code itself — it only reads files that the build scripts already produced.

Main pieces: parse_evidence() reads a results file, scan_student() builds one student's status,
and the api_* functions are the web addresses the browser calls.
"""
```

## 2. Every function gets a docstring

Use this shape. Skip the parts that aren't needed (a 1-line obvious function only needs the first
line), but never skip the first line.

```python
def example(thing, mode):
    """One plain sentence: what it does.

    How it works (only when it isn't obvious): step 1, then step 2, in everyday words.

    thing  what this argument is, plainly.
    mode   what this argument is, plainly.
    Returns: what you get back — show the shape, e.g. {"name": str, "passed": int}.
    Why: the reason this exists, or the tricky case it handles (only when not obvious).
    """
```

**Gloss the jargon.** If you must use a technical word, explain it in a few words the first time:

> `# A "thread" is a second line of work running at the same time as the web server,`
> `# so a long build doesn't freeze the page.`

Words worth glossing in this project: thread, subprocess, regex, route/endpoint, polling, lock.
The shared meanings live in [GLOSSARY.md](GLOSSARY.md) — link there instead of re-explaining.

## 3. Comment the dense lines

Put a short `#` comment **above** any line a newcomer couldn't read at a glance — a regular
expression, a list comprehension, a bit-of-math, a security check.

```python
# Keep only the test lines that end in a "[123 ms]" timing, so log noise is ignored.
lines = [n for n in raw if DURATION_RE.search(n)]
```

## 4. Prefer simple code over clever code

When a function is hard to follow, it's usually better to make the **code** simpler than to write a
long comment apologizing for it. Allowed (and encouraged) moves:

- Unfold a one-line `a if cond else b` into a normal `if/else`.
- Replace a nested list comprehension that hides logic with a plain `for` loop and named variables.
- Replace clever indexing (e.g. using a dict as a switch) with `if/elif/else`.
- Pull a chunk of logic out into its own well-named helper function.
- Remove a performance trick (a cache, a micro-optimization) when it makes the code confusing — a
  little slower is fine here; this tool grades one section at a time, not millions of rows.

**One hard rule:** simplifying must not change what the code *does*. Same inputs → same outputs,
same files written, same web responses. Re-run the checks in [ARCHITECTURE.md](ARCHITECTURE.md#how-to-verify)
after any change.

**Worked example** — real function, before and after:

```python
# BEFORE (expert: a ternary packed into one return)
def evidence_path(stu_dir, verification):
    """The file the verification style produces: run.out for console weeks, else test.out."""
    return stu_dir / ("run.out" if verification == "console" else "test.out")

# AFTER (junior: plain words + a normal if)
def evidence_path(stu_dir, verification):
    """Find the file that holds a student's results for this week.

    Weeks are checked in different ways ("verification"):
      - "console" weeks run the program and save its printout in  run.out
      - other weeks run unit tests and save pass/fail lines in     test.out

    stu_dir       the student's folder (a Path).
    verification  the week's checking style, from rubrics.json.
    Returns the path to the results file (it may not exist yet).
    """
    if verification == "console":
        return stu_dir / "run.out"
    return stu_dir / "test.out"
```

## 5. Some code stays complex on purpose — document it loudly

A few spots are genuinely hard and risky to rewrite (running programs in the background, a text
pipeline whose exact output another part of the app depends on). We **do not** refactor those. We
write extra-careful comments and add a short "⚠ If you change this, watch out for…" note. See
`app/jobs.py` for the model of how to document a hard file well.

## 6. Definition of done

A file is "documented" when:

- [ ] It has a header (section 1).
- [ ] Every function has a docstring (section 2).
- [ ] Every non-obvious line has a comment (section 3).
- [ ] No jargon is left unexplained (or it links to the [GLOSSARY](GLOSSARY.md)).
- [ ] `python -m py_compile` (Python) still passes and the app still behaves the same.

The coverage script reports any file or function that still falls short.

## 7. How this is kept up automatically

You shouldn't have to remember this standard — three things keep it in place as the project grows:

1. **AI assistants apply it by default.** [`../CLAUDE.md`](../CLAUDE.md) (read automatically by the
   Claude Code CLI every session) requires all new/changed code to follow this file and to run the
   coverage checker before finishing. So code written with AI help arrives documented this way.
2. **The checker finds files itself.** `docs/check_docs.py` auto-discovers every `.py` in the repo
   (skipping build/cache folders), so a file you add later is checked with no list to update. Run it
   any time from the repo root: `python docs/check_docs.py`.
3. **A warn-only commit reminder.** `hooks/pre-commit` runs the checker at commit time and prints any
   gaps — but never blocks the commit. Activate it once per clone:

   ```
   git config core.hooksPath hooks
   ```

   To make it *block* commits instead of just warning, change the hook's last line to `exit "$status"`.
