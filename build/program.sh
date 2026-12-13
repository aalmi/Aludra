#!/bin/bash
# Puts the program of the device into a root directory: the service (package frame_service and
# the device descriptions), the plugins that are shipped and the page for phone and computer,
# each without its tests, and the licence of Aludra with its notice.
# Called by build.sh and build/migration_bundle.py (the files for existing devices), so both
# carry the same program. A script of its own so that tests can run it against a fake root.
#
# Usage: program.sh <project directory> <root directory>
#
# What an older run placed there is removed first.
set -euo pipefail
# Folders made here are read by users without rights: never as private as the umask of the builder.
umask 022

SOURCE=${1:?usage: program.sh <project directory> <root directory>}
ROOT=${2:?usage: program.sh <project directory> <root directory>}
PROGRAM=$ROOT/usr/local/lib/aludra

rm -rf "$PROGRAM/service" "$PROGRAM/plugins" "$PROGRAM/remote"
mkdir -p "$PROGRAM/service" "$PROGRAM/remote"
cp -a "$SOURCE/service/frame_service" "$SOURCE/service/devices" "$PROGRAM/service/"
cp -a "$SOURCE/plugins" "$PROGRAM/plugins"
# The template for plugin authors ("shipped": false) does not go onto the device.
shipped=$("$SOURCE/build/shipped-plugins.sh" "$SOURCE/plugins")
for plugin in "$PROGRAM"/plugins/*/; do
    printf '%s\n' "$shipped" | grep -qx "$(basename "$plugin")" || rm -rf "$plugin"
done
cp -a "$SOURCE/remote/page" "$PROGRAM/remote/page"
# The licence of Aludra and its notice go with every copy (GPL-3.0, section 4), and so does the
# notice of the Unicode data the service carries, the names of countries and languages
# (countries.json, language_names.json, Unicode License v3), and that of SunCalc, whose constants
# the calculation of sun and moon uses (frame_kit/astro.py, BSD 2-Clause License).
# (Without install -D, which the install of macOS does not know: the bundle is built there.)
mkdir -p "$ROOT/usr/local/share/doc/aludra"
install -m 644 "$SOURCE/LICENSE" "$SOURCE/NOTICE" "$SOURCE/LICENSES/Unicode-3.0.txt" \
    "$SOURCE/LICENSES/BSD-2-Clause.txt" "$ROOT/usr/local/share/doc/aludra/"
find "$PROGRAM/service" "$PROGRAM/plugins" -depth \( -name tests -o -name __pycache__ \) -exec rm -rf {} +
# Nor what a Mac leaves in folders.
find "$PROGRAM/service" "$PROGRAM/plugins" "$PROGRAM/remote" -name .DS_Store -exec rm -f {} +
# cp -a keeps the modes of the checkout, which follow the umask it was made with. Readable for
# everyone: the data part runs as aludra-plugin and reads its folder (request["plugin_dir"]),
# the converter as aludra-convert, and the service hands out the files of the page.
chmod -R u=rwX,go=rX "$PROGRAM/service" "$PROGRAM/plugins" "$PROGRAM/remote"
echo "Program in the root: $PROGRAM"
