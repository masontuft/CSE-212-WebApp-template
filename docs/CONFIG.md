# config.json — every setting explained

`app/config.json` is the app's settings file. JSON files can't hold comments, so this is the place
that explains each key. The app reads this file on every request (except `dataRoot`, which is read
once at startup). To change a setting, edit the file and reload the page — or use the Admin page,
which edits it for you and keeps a `.bak` backup.

Here's the sample config with each key explained:

```jsonc
{
  // The GitHub organization that owns the student repos. Used to build clone URLs.
  "org": "byui-cse-212",

  // Which term it is, leading every folder/repo name: a season letter (w/s/f) + 2-digit year.
  // s26 = Spring 2026. The Admin page rotates this when a new semester starts.
  "semesterPrefix": "s26",

  // Folder names — leave these as-is. They're relative to the data root (see dataRoot).
  "gradingDir": "grading",     // where student clones + reports live
  "scriptsDir": "scripts",     // where the .sh scripts live
  "rostersDir": "rosters",     // where the roster CSVs live

  // Which bash to run the scripts with. null = auto-detect (prefers Git Bash on Windows). Set this
  // to a full path only if auto-detect picks the wrong one. See resolve_bash() in app/app.py.
  "bashPath": null,

  // Which git to use for per-student clone/pull. null = auto-detect (prefers Git for Windows so it
  // reuses your SSH keys). Set a full path only if auto-detect picks the wrong one. See resolve_git().
  "gitPath": null,

  // WHERE THE DATA LIVES. null = this repo itself (self-contained — the bundled sample just works).
  // Set it to an ABSOLUTE path to point the app at a different checkout that holds the real student
  // folders (e.g. a prove-solutions clone), without moving the app. Read once at startup, so changing
  // it needs a restart. See _resolve_repo_root() in app/app.py and ../docs/ARCHITECTURE.md.
  "dataRoot": null,

  // The sections (class groups) you grade. One entry per section.
  "rosters": [
    {
      "id": "sample",                  // a short internal id
      "label": "Sample Section",       // the name shown in the dropdown
      "csv": "sample_roster.csv",      // the roster file inside rostersDir
      "slug": "sample_roster"          // the folder-safe name used in folder names (usually csv minus ".csv")
    }
  ],

  // The weeks (assignments) you grade. One entry per week.
  "weeks": [
    {
      "week": "01",                    // the two-digit week id, used in folder/repo names
      "label": "W01 Prove",            // the name shown in the dropdown
      "lessonUrl": "https://byui-cse.github.io/cse212-csharp/lesson01/prove"  // the assignment page
    }
    // … one entry per week, 01 through 10 …
  ]
}
```

> The `.jsonc` above is just for showing comments. The real `config.json` is plain JSON with **no
> comments** — don't paste the `//` lines into it.

## Rolling into a new semester

Change `semesterPrefix` (e.g. `s26` → `f26`) and swap in the new roster CSVs. Every folder and repo
name is built from those two things, so nothing else needs to change. The Admin page can do the
prefix change for you.

## Related files

- **`rubrics.json`** — the per-week scoring guide (which criteria, how many points, which test names
  back which criterion). It documents itself: see the `_schema` block at the top of that file.
- **`requirements.txt`** — the Python packages to install (just Flask).
