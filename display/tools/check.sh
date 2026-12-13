#!/bin/sh
# Checks the display: baked shaders up to date, no construct that qmlformat spoils, qmlformat
# without a message, the programs build without a warning, qmllint without a message, all tests
# pass (display/tests and plugins/*/tests), the program ends with 0 on SIGTERM and SIGINT, a
# renamed copy of the template plugin is found by everything without being entered anywhere
# (copied-plugin-check.sh) and a card that prints a QML warning fails the layout check and the
# pictures (warning-check.sh). The last two are left out with --only.
# The test files run side by side, each with a service of its own (parallel_tests.py). --jobs
# says how many at a time (default: the number of processors of the container). Each step says
# how long it took.
# Called by ./check as part "display". Runs in the tools container where Qt is not installed.
# Usage: display/tools/check.sh [--jobs <number>] [--only <part of a test file name>]
set -eu

CONTAINER_NETWORKS=1
# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
run_where_qt_is "$@"

jobs=$(nproc)
if [ "${1:-}" = "--jobs" ]; then
    jobs=$2
    shift 2
fi
only=""
if [ "${1:-}" = "--only" ]; then
    only=$2
fi
failed=0
step_name=""
step_started=0

# Ends the step before (with its time) and names the next one. `step` alone only ends.
step() {
    now=$(date +%s)
    if [ -n "$step_name" ]; then
        printf -- '   (%s: %s s)\n' "$step_name" "$((now - step_started))"
    fi
    step_name=${1:-}
    step_started=$now
    [ -z "$step_name" ] || printf -- '-- %s\n' "$step_name"
}

qml_files() {
    # tests/plugins/broken is broken on purpose: a syntax error the frame has to survive.
    find "$repo/display" "$repo/plugins" -name '*.qml' -not -path '*/build/*' -not -path '*/dist/*' \
        -not -path '*/tests/plugins/broken/*' | sort
}

step "shaders"
"$tools/bake-shaders.sh" --check || failed=1
step "qmlformat"
# First what qmlformat would spoil without a word (tests/static/qml_rules.py).
(cd "$repo" && python3 -B -m tests.static.qml_rules) || failed=1
# shellcheck disable=SC2046  # the file names of the project hold no spaces
unformatted $(qml_files) || failed=1
step "build"
build_programs
step "qmllint"
# shellcheck disable=SC2046  # the file names of the project hold no spaces
lint_qml $(qml_files) || failed=1
step "tests of the C++ parts"
"$build_dir/aludra-display-units" -silent || failed=1
# Once with each event dispatcher of Qt on Linux (GLib, and Qt's own): they call the hooks of
# the event loop at different moments.
"$build_dir/aludra-display-watchdog" -silent || failed=1
QT_NO_GLIB=1 "$build_dir/aludra-display-watchdog" -silent || failed=1
# The QML tests offscreen and with shaders (headless Wayland, software GL), the test files of the
# plugins, the stop check (status 0 on SIGTERM and SIGINT) and the tests against the real service
# (test mode, mock sources). --only with a name no test has fails: it would test nothing.
step "test files, side by side"
(cd "$repo" && python3 -B display/tools/parallel_tests.py "$build_dir" --jobs "$jobs" \
    --only "$only") || failed=1
if [ -z "$only" ]; then
    step "a plugin copied from the template needs no change outside its folder"
    "$tools/copied-plugin-check.sh" || failed=1
    step "layout check and pictures fail on a QML warning (a deliberately broken card)"
    "$tools/warning-check.sh" || failed=1
fi
step
exit "$failed"
