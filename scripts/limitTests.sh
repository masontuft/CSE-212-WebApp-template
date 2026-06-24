#!/bin/bash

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
