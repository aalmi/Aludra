#!/bin/bash
# Installs the packages only the sealed system has: RAUC, which writes an update into the free slot
# (docs/updates.md). Called by build.sh with MODE=sealed, in the build container, before
# the list of packages is written, which names them too.
#
# Usage: sealed-packages.sh <project dir> <image root> <work dir>
#   <work dir>/layer         what the packages add to the image root, as the upper layer of an
#                            overlay: sealed.sh lays it over the image root
#   <work dir>/packages.txt  the packages, in the form of packages.txt (build.sh)
#
# The image root stays as build.sh left it, so the image with one system partition gets none of
# it. Made anew only when the packages of the image root, the archive state or the list change.
set -euo pipefail

SRC=${1:?usage: sealed-packages.sh <project dir> <image root> <work dir>}
R=${2:?} D=${3:?}
# shellcheck source=pins.env
. "$SRC/build/pins.env"
SNAPSHOT=http://snapshot.debian.org/archive
WANTED="rauc rauc-service"
STATE=$D/made-from
O=$D/root
# shellcheck disable=SC2016 # the format of dpkg-query, no variables of the shell
LISTED='${Package} ${Version} source ${source:Package} ${source:Version} built-using ${Built-Using}\n'

made_from() {
    printf '%s\n%s\n' "$WANTED" "$DEBIAN_SNAPSHOT"
    sha256sum "$R/var/lib/dpkg/status"
}

# Mounts an overlay over the image root at $O whose upper layer is the layer, with what chroot needs.
open_overlay() {
    close_overlay
    rm -rf "$D/layer" "$D/overlay-work"
    mkdir -p "$D/layer" "$D/overlay-work" "$O"
    mount -t overlay overlay -o "lowerdir=$R,upperdir=$D/layer,workdir=$D/overlay-work" "$O"
    mount -t proc proc "$O/proc"
    mount -t sysfs sys "$O/sys"
    mount --bind /dev "$O/dev"
}

close_overlay() {
    for place in dev sys proc ""; do umount -lf "$O/$place" 2>/dev/null || true; done
}

# The packages from the same state of the archive as everything else.
install_packages() {
    {
        printf 'deb [check-valid-until=no] %s/debian/%s %s main\n' \
            "$SNAPSHOT" "$DEBIAN_SNAPSHOT" trixie "$SNAPSHOT" "$DEBIAN_SNAPSHOT" trixie-updates
        printf 'deb [check-valid-until=no] %s/debian-security/%s %s-security main\n' \
            "$SNAPSHOT" "$DEBIAN_SNAPSHOT" trixie
    } > "$O/etc/apt/sources.list"
    chroot "$O" apt-get update -qq
    chroot "$O" dpkg-query -W -f "$LISTED" | LC_ALL=C sort > "$D/before.txt"
    # shellcheck disable=SC2086 # a list of package names, each a word of its own
    chroot "$O" env DEBIAN_FRONTEND=noninteractive \
        apt-get install -y -qq --no-install-recommends $WANTED >/dev/null
    chroot "$O" dpkg-query -W -f "$LISTED" | LC_ALL=C sort | comm -13 "$D/before.txt" - > "$D/packages.txt"
    chroot "$O" apt-get clean
}

# What apt left in the layer besides the packages: its lists, caches and logs, and the sources of
# the build. Gone from the upper layer, the files of the image root show through again.
tidy_layer() {
    rm -rf "$D/layer/var/lib/apt/lists" "$D/layer/var/cache" "$D/layer/var/log" \
        "$D/layer/etc/apt/sources.list"
    [ ! -d "$D/layer/var/lib/dpkg" ] || find "$D/layer/var/lib/dpkg" -name '*-old' -delete
}

wanted=$(made_from | sha256sum | cut -c1-16)
if [ -d "$D/layer" ] && [ -s "$D/packages.txt" ] && [ "$(cat "$STATE" 2>/dev/null)" = "$wanted" ]; then
    echo "Packages of the sealed system: unchanged"
    exit 0
fi
mkdir -p "$D"
rm -f "$STATE" "$D/packages.txt"
trap close_overlay EXIT
open_overlay
install_packages
close_overlay
tidy_layer
rm -rf "$D/overlay-work"
echo "$wanted" > "$STATE"
echo "Packages of the sealed system: $(wc -l < "$D/packages.txt") ($WANTED and what they need)"
