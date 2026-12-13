#!/bin/sh
# Shows that the layout check and the pictures fail on a QML warning: copies the deliberately
# broken card display/tests/plugins/throwing (its text throws a TypeError, the card stays empty
# but keeps every layout rule) to plugins/throwing_probe, where both find it by themselves, and
# expects the layout check of its card and the picture of its card to fail with that warning.
# The copy is removed afterwards. Should a hard abort leave it behind, it is ignored by git and
# kept off the image ("shipped": false in its plugin.json). Called by display/tools/check.sh. Runs in the tools container
# where Qt is not installed.
# Usage: display/tools/warning-check.sh
set -eu

# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
run_where_qt_is "$@"

name=throwing_probe
copy="$repo/plugins/$name"
out=$(mktemp -d)

# shellcheck disable=SC2329  # called by the trap below
clean_up() {
    stop_mock
    rm -rf "$copy" "$out"
}

rm -rf "$copy" # what an interrupted run left behind
trap clean_up EXIT
cp -R "$repo/display/tests/plugins/throwing" "$copy"
sed -i "s/\"id\": \"throwing\"/\"id\": \"$name\"/" "$copy/plugin.json"

build_programs
test_environment
start_mock
tests="$build_dir/aludra-display-tests"
status=0

# Passes if the run failed and its output names the TypeError of the card.
expect_warning() {
    what=$1
    shift
    if "$@" >"$out/run.log" 2>&1; then
        echo "error: the $what passed although the card printed a warning:"
        status=1
    elif ! grep -q "TypeError" "$out/run.log"; then
        echo "error: the $what failed, but not because of the warning of the card:"
        status=1
    else
        echo "the $what fails on the warning of the broken card, as it should"
        return 0
    fi
    cat "$out/run.log"
}

expect_warning "layout check" env QT_QPA_PLATFORM=offscreen "$tests" -silent \
    -input "$repo/display/tests/logic/tst_layout_landscape.qml" "Layout::test_plugin_views:$name-card"
mkdir -p "$out/shots"
expect_warning "picture" in_cage "$out" "$tests" -silent -input "$tools/shots/tst_shots.qml" \
    "Shots::test_views:plugin-$name-card"
exit "$status"
