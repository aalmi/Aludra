#!/bin/bash
# Makes the start image (initrd) of the sealed system with dracut: Debian's initramfs-tools cannot
# set up dm-verity, dracut with systemd-veritysetup can (docs/updates.md). Called by
# build.sh with MODE=sealed, in the build container.
#
# Usage: initrd.sh <project dir> <image root> <work dir> <kernel version>
#   <work dir>/initrd.img    the start image
#   <work dir>/packages.txt  the packages it needs beyond those of the image (dracut,
#                            systemd-cryptsetup), in the form of packages.txt (build.sh)
#
# dracut runs inside the image itself, so that the start image holds the systemd, the kernel
# modules and the libraries of the image. It runs in an overlay over the image root: dracut and
# its packages never get into the image (the device does not make start images), and the image
# root stays as build.sh left it. Made anew only when something it is made from changes: kernel,
# packages, the archive state, the files of build/sealed.
set -euo pipefail

SRC=${1:?usage: initrd.sh <project dir> <image root> <work dir> <kernel version>}
R=${2:?} D=${3:?} KVER=${4:?}
# shellcheck source=pins.env
. "$SRC/build/pins.env"
SNAPSHOT=http://snapshot.debian.org/archive
# The configuration and the module of the project: build/sealed/dracut
OWN=$SRC/build/sealed/dracut
STATE=$D/made-from
O=$D/root
# shellcheck disable=SC2016 # the format of dpkg-query, no variables of the shell
LISTED='${Package} ${Version} source ${source:Package} ${source:Version} built-using ${Built-Using}\n'

made_from() {
    printf '%s\n%s\n' "$KVER" "$DEBIAN_SNAPSHOT"
    sha256sum "$R/var/lib/dpkg/status"
    (cd "$OWN" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum)
}

# Mounts a fresh overlay over the image root at $O, with what chroot needs.
open_overlay() {
    close_overlay
    rm -rf "$D/upper" "$D/overlay-work"
    mkdir -p "$D/upper" "$D/overlay-work" "$O"
    mount -t overlay overlay -o "lowerdir=$R,upperdir=$D/upper,workdir=$D/overlay-work" "$O"
    mount -t proc proc "$O/proc"
    mount -t sysfs sys "$O/sys"
    mount --bind /dev "$O/dev"
}

close_overlay() {
    for place in dev sys proc ""; do umount -lf "$O/$place" 2>/dev/null || true; done
}

# The packages of dracut from the same state of the archive as everything else.
install_dracut() {
    {
        printf 'deb [check-valid-until=no] %s/debian/%s %s main\n' \
            "$SNAPSHOT" "$DEBIAN_SNAPSHOT" trixie "$SNAPSHOT" "$DEBIAN_SNAPSHOT" trixie-updates
        printf 'deb [check-valid-until=no] %s/debian-security/%s %s-security main\n' \
            "$SNAPSHOT" "$DEBIAN_SNAPSHOT" trixie
    } > "$O/etc/apt/sources.list"
    chroot "$O" apt-get update -qq
    chroot "$O" dpkg-query -W -f "$LISTED" | LC_ALL=C sort > "$D/before.txt"
    # The kernel hooks of dracut would make a start image of their own on the way: not wanted.
    chroot "$O" env INITRD=No DEBIAN_FRONTEND=noninteractive \
        apt-get install -y -qq --no-install-recommends dracut-core systemd-cryptsetup >/dev/null
    chroot "$O" dpkg-query -W -f "$LISTED" | LC_ALL=C sort | comm -13 "$D/before.txt" - > "$D/packages.txt"
}

make_initrd() {
    rm -rf "$O/usr/lib/dracut/modules.d/90aludra"
    cp -R "$OWN/90aludra" "$O/usr/lib/dracut/modules.d/90aludra"
    install -m 644 "$OWN/aludra.conf" "$O/etc/dracut.conf.d/aludra.conf"
    chroot "$O" env SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-0}" \
        dracut --quiet --force --kver "$KVER" /tmp/aludra-initrd.img
    cp "$O/tmp/aludra-initrd.img" "$D/initrd.img"
}

wanted=$(made_from | sha256sum | cut -c1-16)
if [ -s "$D/initrd.img" ] && [ "$(cat "$STATE" 2>/dev/null)" = "$wanted" ]; then
    echo "Start image of the sealed system: unchanged"
    exit 0
fi
mkdir -p "$D"
rm -f "$STATE" "$D/initrd.img"
trap close_overlay EXIT
open_overlay
install_dracut
make_initrd
close_overlay
rm -rf "$D/upper" "$D/overlay-work"
echo "$wanted" > "$STATE"
echo "Start image of the sealed system: $(du -h "$D/initrd.img" | cut -f1), with $(wc -l < "$D/packages.txt") more packages"
