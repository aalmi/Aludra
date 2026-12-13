#!/bin/sh
# The display part of `./check-plugin <id>`: checks and shows one plugin of plugins/<id>/ without
# the tablet. Baked shaders up to date, qmlformat and qmllint without a message, its own tests
# (tests/tst_*.qml), the
# layout of each of its views in landscape and portrait, and a picture of every view and of its
# generated settings page in both shapes. The views come from the plugin's own folder
# (tests/views.json and tests/data/, see display/tests/mock_views.py).
# Result: display/build/plugin-check/<id>/shots/<shape>-plugin-<id>-<view>.png
# Runs in the tools container where Qt is not installed.
# Usage: display/tools/plugin-check.sh <id>
set -eu

# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
run_where_qt_is "$@"

id=$1
plugin="$repo/plugins/$id"
out="$repo/display/build/plugin-check/$id"
failed=0

step() {
    printf -- '-- %s\n' "$1"
}

# The views of the plugin as <id>-<name>, one per line (a message and the end if unusable).
views=$(cd "$repo" && python3 -B -m display.tests.mock_views "$id") || exit 1

# The arguments that limit a run to the views of this plugin: <case>::<function>:<prefix><view>.
only_views() {
    for view in $views; do
        printf '%s:%s%s\n' "$1" "$2" "$view"
    done
}

step "shaders"
"$tools/bake-shaders.sh" --check || failed=1
step "qmlformat"
if ! (cd "$repo" && python3 -B -m tests.static.qml_rules "plugins/$id"); then
    failed=1
fi
# shellcheck disable=SC2046  # the file names of the project hold no spaces
unformatted $(find "$plugin" -name '*.qml' | sort) || failed=1
step "build"
build_programs
step "qmllint"
# shellcheck disable=SC2046  # the file names of the project hold no spaces
lint_qml $(find "$plugin" -name '*.qml' | sort) || failed=1

test_environment
start_mock
trap stop_mock EXIT
tests="$build_dir/aludra-display-tests"

step "tests of the plugin"
for file in "$plugin"/tests/tst_*.qml; do
    [ -e "$file" ] || continue
    QT_QPA_PLATFORM=offscreen "$tests" -silent -input "$file" || failed=1
done

step "layout of every view, landscape and portrait"
for shape in landscape portrait; do
    # shellcheck disable=SC2046  # one argument per view
    QT_QPA_PLATFORM=offscreen "$tests" -silent -input "$repo/display/tests/logic/tst_layout_$shape.qml" \
        Layout::test_files_of_the_plugins_are_usable $(only_views Layout::test_plugin_views "") || failed=1
done

step "pictures"
rm -rf "$out/shots"
mkdir -p "$out/shots"
take_pictures() {
    # shellcheck disable=SC2046  # one argument per view
    ALUDRA_SCREEN=$1 in_cage "$out" "$tests" -silent -input "$tools/shots/$2" \
        $(only_views Shots::test_views plugin-) "Shots::test_views:plugin-$id-settings" || failed=1
}
take_pictures 1280x800 tst_shots.qml
take_pictures 800x1280 tst_shots_portrait.qml
for view in $views "$id-settings"; do
    for shape in landscape portrait; do
        if [ ! -s "$out/shots/$shape-plugin-$view.png" ]; then
            echo "the picture $shape-plugin-$view.png is missing"
            failed=1
        fi
    done
done
find "$out/shots" -name '*.png' | sort | sed "s|^$repo/||"
exit "$failed"
