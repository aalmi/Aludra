#!/bin/sh
# Builds the display for the device (Debian trixie, amd64) and puts everything it needs into
# display/dist/, laid out as on the device:
#
#   display/dist/usr/local/lib/aludra/display/aludra-display   the start program
#   display/dist/usr/local/lib/aludra/display/qml/                 the frame and the module Frame
#   display/dist/usr/local/lib/aludra/display/fonts/               Inter, Noto Sans Arabic
#   display/dist/usr/local/lib/aludra/plugins/<id>/                the plugins shipped with it
#
# Copy the content of display/dist/ to the root of the device. Runs in the tools container
# (linux/amd64), also on a machine with another processor. Packages the device needs at run
# time: display/README.md.
# Usage: display/tools/build.sh
set -eu

CONTAINER_PLATFORM=linux/amd64
# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
if [ "$(uname -m)" != "x86_64" ]; then
    exec "$tools/container.sh" --platform "$CONTAINER_PLATFORM" /work/display/tools/build.sh "$@"
fi
run_where_qt_is "$@"

target="$repo/display/dist/usr/local/lib/aludra"
rm -rf "$repo/display/dist"
mkdir -p "$target/display/fonts" "$target/plugins"

"$tools/bake-shaders.sh" --check
build_programs
strip -o "$target/display/aludra-display" "$build_dir/aludra-display"

# Sources of shaders stay behind: the device loads the baked *.qsb only.
(cd "$repo/display" && find qml -type f ! -name '*.frag' -exec cp --parents {} "$target/display/" \;)
cp "$repo"/rootfs/usr/local/share/aludra/fonts/*.ttf "$target/display/fonts/"
cp "$repo"/rootfs/usr/local/share/aludra/fonts/*LICENSE.txt "$target/display/fonts/"

# Each plugin that goes onto the device whole (description, data part, display part), without
# its tests.
for name in $("$repo/build/shipped-plugins.sh" "$repo/plugins"); do
    (cd "$repo/plugins" && find "$name" -type f ! -path '*/tests/*' ! -name '*.frag' \
        ! -path '*/__pycache__/*' -exec cp --parents {} "$target/plugins/" \;)
done

echo "built for $(uname -m): $repo/display/dist"
(cd "$repo/display/dist" && find . -type f | wc -l | xargs echo "files:" && du -sh . | cut -f1 | xargs echo "size:")
