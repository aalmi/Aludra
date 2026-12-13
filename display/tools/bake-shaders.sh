#!/bin/sh
# Bakes the fragment shaders (*.frag) of the display and of the plugins into the *.frag.qsb files
# that Qt 6 loads at run time. The baked files are checked in, because the device has no `qsb`.
# Needs `qsb` (Debian: qt6-shader-baker): run it through tools/container.sh.
#
# The variants must be exactly those of Qt's own vertex shader (100 es, 120, 150). Measured on the
# device: with an additional "300 es" linking failed under eglfs.
#
# Usage: bake-shaders.sh           bake all shaders in place
#        bake-shaders.sh --check   fail if a checked-in *.qsb is not what its source gives
set -eu

repo=$(cd "$(dirname "$0")/../.." && pwd)
qsb=${QSB:-/usr/lib/qt6/bin/qsb}
check=${1:-}
stale=0

for source in "$repo"/display/qml/Frame/shaders/*.frag "$repo"/plugins/*/shaders/*.frag; do
    [ -e "$source" ] || continue
    if [ "$check" = "--check" ]; then
        fresh=$(mktemp)
        "$qsb" --glsl "100 es,120,150" -o "$fresh" "$source"
        if ! cmp -s "$fresh" "$source.qsb"; then
            echo "$source.qsb is not up to date: run display/tools/bake-shaders.sh" >&2
            stale=1
        fi
        rm -f "$fresh"
    else
        "$qsb" --glsl "100 es,120,150" -o "$source.qsb" "$source"
        echo "baked $source.qsb"
    fi
done
exit "$stale"
