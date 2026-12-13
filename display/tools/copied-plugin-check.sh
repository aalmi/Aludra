#!/bin/sh
# Shows that a plugin comes into being without a change outside its folder (CONTRIBUTING.md):
# copies the template plugins/example to plugins/copied_probe, renames it the way
# docs/plugins.md tells an author to, and runs ./check-plugin over the copy. That passes
# only if the service lists the copy and runs its data part, its tests are found the way ./check
# finds them, the display loads its card and its large view from the state, the layout check goes
# through its views in both shapes, and pictures of its views and of its generated settings page
# come out, all of it without the copy being entered anywhere. The copy is removed afterwards.
# Called by display/tools/check.sh as its last step. Runs in the tools container where Qt is not
# installed.
# Usage: display/tools/copied-plugin-check.sh
set -eu

# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
run_where_qt_is "$@"

name=copied_probe
type=CopiedProbe
copy="$repo/plugins/$name"
pictures="$repo/display/build/plugin-check/$name"

remove_copy() {
    rm -rf "$copy"
}

remove_copy # what an interrupted run left behind
trap remove_copy EXIT
cp -R "$repo/plugins/example" "$copy"
find "$copy" -name __pycache__ -prune -exec rm -rf {} +
for file in "$copy"/Example*.qml; do
    mv "$file" "$copy/$type${file##*/Example}"
done
mv "$copy/tests/tst_example.qml" "$copy/tests/tst_$name.qml"
# The names of the types, the package of the data part and the id. Nothing else is touched.
find "$copy" -type f \( -name '*.qml' -o -name '*.py' \) -exec sed -i \
    -e "s/Example/$type/g" -e "s/plugins\.example/plugins.$name/g" {} +
sed -i -e "s/\"id\": \"example\"/\"id\": \"$name\"/" -e '/"shipped": false/d' "$copy/plugin.json"

status=0
"$repo/check-plugin" "$name" || status=1
shots=$(find "$pictures/shots" -name '*.png' 2>/dev/null | wc -l)
# Six views and the settings page, in two shapes.
if [ "$shots" -lt 14 ]; then
    echo "error: only $shots pictures of the copied plugin came out, expected 14"
    status=1
fi
exit "$status"
