#!/bin/sh
# Takes a picture of every view of the display at 1280 x 800 and at 800 x 1280 (the views of
# tools/shots/Views.js and SettingsViews.js, against the mock service, with real shaders in a headless Wayland
# compositor). With ALUDRA_REFERENCE set to a folder of reference pictures (relative to the
# project directory) it puts each next to its reference picture landscape-<name>.png or
# portrait-<name>.png there. Without it the pictures are only taken. The views every plugin
# brings in its own folder (plugin-<id>-<view>, see tests/mock_views.py) are taken as well,
# they have no reference picture.
#
# Result in display/build/compare/:
#   shots/<shape>-<name>.png     the picture of the display
#   sheets/<shape>-<name>.png    reference | display | difference (clear differences in red)
#   summary.txt                  per view: share of clearly different pixels, and the worst
#                                64-pixel tile
#
# The numbers are an aid for the eye, not a verdict: the reference pictures show the web surface
# in Chrome on a Mac, so every glyph edge differs slightly. A pixel counts as different when a
# colour channel is off by more than a quarter of its range (see compare.cpp). Views above
# 2.5 % are marked "look": below that only glyph edges, the turning moon and the running bars
# differ in practice. Above it something has another size, place or colour. In portrait the
# display departs from the reference pictures on purpose, so most of its views are above the
# mark by design.
# Usage: display/tools/compare.sh [landscape|portrait] [name of one view]
set -eu

# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
run_where_qt_is "$@"

look_above=2.5
out="$repo/display/build/compare"
rm -rf "$out"
mkdir -p "$out/shots" "$out/sheets"

shapes="landscape portrait"
case "${1:-}" in
    landscape | portrait)
        shapes=$1
        shift
        ;;
esac

build_programs
test_environment
start_mock
trap stop_mock EXIT

# Takes the pictures of one shape: size of the screen, file of the run, and optionally the one
# view the run is limited to. A view that could not be taken, or printed a QML warning while it
# was prepared, makes the run fail at the end. The other pictures are compared all the same.
failed=0
take_pictures() {
    if ! ALUDRA_SCREEN=$1 in_cage "$out" "$build_dir/aludra-display-tests" -silent -input "$tools/shots/$2" \
        ${3:+"Shots::test_views:$3"}; then
        echo "error: not every picture could be taken, or a view printed a warning (see above)" >&2
        failed=1
    fi
}

for shape in $shapes; do
    case "$shape" in
        landscape) take_pictures 1280x800 tst_shots.qml "${1:-}" ;;
        portrait) take_pictures 800x1280 tst_shots_portrait.qml "${1:-}" ;;
    esac
done

: >"$out/summary.txt"
for shot in "$out"/shots/*.png; do
    [ -e "$shot" ] || continue
    name=$(basename "$shot" .png)
    reference="$repo/${ALUDRA_REFERENCE:-}/$name.png"
    if [ -z "${ALUDRA_REFERENCE:-}" ] || [ ! -e "$reference" ]; then
        printf '%-54s %s\n' "$name" "no reference picture" | tee -a "$out/summary.txt"
        continue
    fi
    numbers=$("$build_dir/aludra-display-compare" "$reference" "$shot" "$out/sheets/$name.png")
    share=${numbers% *}
    mark=$(awk -v share="$share" -v limit="$look_above" 'BEGIN { print (share > limit) ? "look" : "ok" }')
    printf '%-54s %6s %%   worst tile %5s %%   %s\n' "$name" "$share" "${numbers#* }" "$mark" \
        | tee -a "$out/summary.txt"
done
exit "$failed"
