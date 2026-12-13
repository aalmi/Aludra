#!/bin/sh
# Prints the names of the plugins in a directory that go onto the device, one per line: all of
# them except those whose plugin.json says "shipped": false (the template for authors).
# Used by build/build.sh and display/tools/build.sh, so both leave out the same ones.
# Usage: build/shipped-plugins.sh <directory with the plugins>
set -eu

for description in "$1"/*/plugin.json; do
    [ -e "$description" ] || continue
    if grep -Eq '"shipped"[[:space:]]*:[[:space:]]*false' "$description"; then
        continue
    fi
    basename "$(dirname "$description")"
done
