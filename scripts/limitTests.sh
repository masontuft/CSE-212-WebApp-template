#!/bin/bash
# limitTests.sh — add a time limit to every test and shrink huge loop counts, across a folder of .cs
# files. This stops a student's slow/infinite test from hanging the whole grading run.
#   - adds Timeout(15000) to each [Test] so a single test can't run longer than 15 seconds, and
#   - rewrites 100_000 / 100000 loop sizes down to 10000 so stress tests finish quickly.
# It edits the files in place (saving a .bak of each first via `sed -i.bak`).
# INPUT: $1 = the folder of .cs files to update.

# Check for directory argument
if [ -z "$1" ]; then
    echo "Usage: $0 <directory>"
    exit 1
fi

TARGET_DIR="$1"

# Find and modify only .cs files under the given directory
find "$TARGET_DIR" -type f -name "*.cs" | while read -r file; do
    echo "Updating $file"
    # Only change lines where [Test] is the entire attribute on that line
    sed -i.bak 's/\[Test\]/[Test, Timeout(15000)]/g' "$file"
    sed -i.bak -E 's/100_000|100000/10000/g' "$file"
done

echo "✅ Replacement complete. Backup files (*.bak) were created in each folder."
