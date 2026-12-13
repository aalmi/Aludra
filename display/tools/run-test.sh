#!/bin/sh
# Runs one test file (or the files of a directory) with full output, for working on a test.
# Draws offscreen (software) unless --cage is given (headless Wayland, shaders really draw. The
# screen is 1280 x 800 unless ALUDRA_SCREEN names another size, e.g. ALUDRA_SCREEN=800x1280).
# Usage: display/tools/run-test.sh [--cage] <tst_file.qml or directory> [test function ...]
set -eu

# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
run_where_qt_is "$@"

cage=""
if [ "${1:-}" = "--cage" ]; then
    cage=1
    shift
fi
case "$1" in
    /*) input=$1 ;;
    *) input="$repo/$1" ;;
esac
shift

build_programs
test_environment
start_mock
trap stop_mock EXIT
if [ -n "$cage" ]; then
    in_cage "$repo/display" "$build_dir/aludra-display-tests" -input "$input" "$@"
else
    QT_QPA_PLATFORM=offscreen "$build_dir/aludra-display-tests" -input "$input" "$@"
fi
