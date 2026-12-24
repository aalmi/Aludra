#!/bin/sh
# Makes the pictures of the READMEs again, from the real display and the real phone page with the
# example data of the mock service. No device is involved.
#
# Usage: docs/tools/pictures.sh   (needs Docker, Node 24, Chrome and cwebp, about three minutes)
#
# The display is built and drawn in its tools container (display/tools/container.sh) and leaves
# its pictures in display/build/pictures/shots. docs/tools/pictures.py turns them and those of the
# phone page into the small WebP files of docs/images.
set -eu

if [ "${1:-}" != "--inside" ]; then
    here=$(cd "$(dirname "$0")" && pwd)
    repo=$(cd "$here/../.." && pwd)
    if ! command -v cwebp >/dev/null 2>&1; then
        echo "error: cwebp is missing: brew install webp" >&2
        exit 1
    fi
    "$repo/display/tools/container.sh" sh /work/docs/tools/pictures.sh --inside
    cd "$repo"
    python3 -m remote.tools.shots --out display/build/pictures/remote
    python3 docs/tools/pictures.py display/build/pictures
    exit 0
fi

# shellcheck source=../../display/tools/lib.sh
. /work/display/tools/lib.sh
work=/work/display/build/pictures
here=/work/docs/tools
rm -rf "$work"
mkdir -p "$work/shots"
build_programs
test_environment
# The test program loads files only from allowed folders. The scene lies here.
export ALUDRA_TESTS="$ALUDRA_TESTS:$here"
start_mock
trap stop_mock EXIT
ALUDRA_SCREEN=1280x800 in_cage "$work" "$build_dir/aludra-display-tests" -silent \
    -input "$here/tst_pictures.qml"
