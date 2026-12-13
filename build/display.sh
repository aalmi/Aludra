#!/bin/bash
# Puts the built display into the image.
# Called by build.sh. A script of its own so that tests can run it against a fake image root.
#
# Usage: display.sh <project directory> <root directory of the image>
#
# The display is not built here: display/tools/build.sh has to have run before, its result
# (display/dist) is copied. Its unit (aludra-display.service) is enabled by build.sh with
# the other units.
#
# build.sh reuses the image root between runs: the display of an older build is removed first.
set -euo pipefail
# What is made here is read by the user of the display: never as private as the umask of the builder.
umask 022

SOURCE=${1:?usage: display.sh <project directory> <image root>}
ROOT=${2:?usage: display.sh <project directory> <image root>}
BUILT=$SOURCE/display/dist/usr/local/lib/aludra/display
INSTALLED=$ROOT/usr/local/lib/aludra

if [ ! -f "$BUILT/aludra-display" ] || [ ! -f "$BUILT/qml/app/Main.qml" ]; then
    echo "ERROR: the display is not built: run display/tools/build.sh first" >&2
    exit 1
fi

rm -rf "$INSTALLED/display"
mkdir -p "$INSTALLED"
cp -a "$BUILT" "$INSTALLED/display"
# cp -a keeps the modes of the build, which follow the umask it ran with: with 077 the user of the
# display could read none of it (a black screen). Readable for everyone, the program executable.
chmod -R u=rwX,go=rX "$INSTALLED/display"
chmod 755 "$INSTALLED/display/aludra-display"
find "$INSTALLED/display" -name .DS_Store -exec rm -f {} +
echo "Display in the image: $INSTALLED/display"
