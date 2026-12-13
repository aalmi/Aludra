#!/bin/bash
# Stops the build when the image holds other QML modules than build/qml-modules.txt allows: as
# Debian packages qml6-module-* and as folders with a qmldir anywhere below /usr.
# Called by build.sh after the packages and the display are in place. A script of its own so
# that tests can run it against a fake image root.
#
# Usage: qml-modules.sh <project directory> <root directory of the image>
set -euo pipefail

SOURCE=${1:?usage: qml-modules.sh <project directory> <image root>}
ROOT=${2:?usage: qml-modules.sh <project directory> <image root>}
LIST=$SOURCE/build/qml-modules.txt

# allowed <kind>: the entries of one kind in the list, sorted (modules as their qmldir).
allowed() {
    awk -v kind="$1" '$1 == kind && kind == "package" { print $2 }
        $1 == kind && kind == "module" { print $2 "/" $3 "/qmldir" }' "$LIST" | LC_ALL=C sort
}

# shellcheck disable=SC2016 # the format of dpkg-query, no variables of the shell
installed=$(chroot "$ROOT" dpkg-query -W -f '${db:Status-Status} ${Package}\n' 'qml6-module-*' 2>/dev/null |
    awk '$1 == "installed" { print $2 }' | LC_ALL=C sort)
found=$(cd "$ROOT" && find usr -name qmldir -type f | sed 's|^|/|' | LC_ALL=C sort)

status=0
# compare <what> <allowed> <present>: name every difference.
compare() {
    local extra missing
    extra=$(LC_ALL=C comm -13 <(printf '%s\n' "$2") <(printf '%s\n' "$3") | grep . || true)
    missing=$(LC_ALL=C comm -23 <(printf '%s\n' "$2") <(printf '%s\n' "$3") | grep . || true)
    if [ -n "$extra" ]; then
        echo "ERROR: $1 not in build/qml-modules.txt:" >&2
        printf '%s\n' "$extra" | sed 's/^/  /' >&2
        status=1
    fi
    if [ -n "$missing" ]; then
        echo "ERROR: $1 in build/qml-modules.txt but not in the image:" >&2
        printf '%s\n' "$missing" | sed 's/^/  /' >&2
        status=1
    fi
}
compare "QML module packages" "$(allowed package)" "$installed"
compare "QML modules (qmldir)" "$(allowed module)" "$found"
[ "$status" = 0 ] && echo "QML modules in the image: as build/qml-modules.txt says"
exit "$status"
