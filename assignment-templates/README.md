# assignment-templates/

Teacher-provided C# test files for the weeks that need them (04, 10, and the final project).

These are **course materials, not app code** — there are no functions to document here. They exist
because some weeks must grade every student against the *same* teacher tests. The `fix*.sh` scripts
copy the right file from here into each student's project before grading:

| Folder | Used by | Copied into each student's… |
|---|---|---|
| `04/` | `scripts/fix4.sh` | W04 `test-prove-04/` project |
| `10/` | `scripts/fix10.sh` | W10 `test-prove-10/` project |
| `AllPlaylistTests/`, `final/` | `scripts/fix14.sh`, `scripts/fixfinal.sh` | final-project `PlaylistTests/` project |

If a week's teacher tests change, update the file here and re-run that week's `fix*` script.
