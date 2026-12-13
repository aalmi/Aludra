#!/bin/bash
# Makes a RAUC bundle of a sealed system (docs/updates.md): format verity, the system as
# the image of the slot class rootfs with the hash index for adaptive updates, and its root hash
# beside it, which update/post-install writes into grubenv. Runs where rauc and mksquashfs are
# (a Debian container: packages rauc, squashfs-tools), with nothing of the device.
#
# Usage: build/bundle.sh <system> <root hash file> <version> <cert> <key> <bundle>
#   <system>, <root hash file>  out/aludra-system.img and out/aludra-system.roothash of
#                               build/run.sh sealed (or a changed copy, build/vm_update.py)
#   <cert>, <key>               what signs the bundle: a signing certificate and its key of
#                               build/update-keys.sh. The project's lies with GitHub, in the
#                               environment of the release (docs/updates.md), an own one
#                               with whoever builds his own systems. Tests make throwaway ones.
#   COMPATIBLE=<kind>           the kind of device the bundle is for, aludra-baytrail unless
#                               given (a test makes one for another device with it)
#   KEYRING=<file>              root certificate and CRL to check the new bundle against, as a
#                               device does (the options of [keyring] in /etc/rauc/system.conf):
#                               a bundle a device would refuse does not leave the build.
set -euo pipefail

[ $# = 6 ] || { echo "usage: build/bundle.sh <system> <root hash file> <version> <cert> <key> <bundle>" >&2; exit 1; }
system=$1 roothash=$2 version=$3 cert=$4 key=$5 bundle=$6
here=$(cd "$(dirname "$0")" && pwd)
# The kind of device a bundle is for, as /etc/rauc/system.conf names it
COMPATIBLE=${COMPATIBLE:-aludra-baytrail}
SYSTEM_CONF=$here/sealed/rootfs/etc/rauc/system.conf
grep -Eqx '[0-9a-f]{64}' "$roothash" || { echo "error: $roothash holds no root hash" >&2; exit 1; }
printf '%s\n' "$version" | grep -Eqx '[0-9A-Za-z.+~-]{1,64}' ||
    { echo "error: a version is letters, digits and . + ~ - (at most 64)" >&2; exit 1; }

content=$(mktemp -d)
trap 'rm -rf "$content"' EXIT
ln "$system" "$content/aludra-system.img" 2>/dev/null ||
    cp --sparse=always "$system" "$content/aludra-system.img"
cp "$roothash" "$content/aludra-system.roothash"
cat > "$content/manifest.raucm" <<EOF
[update]
compatible=$COMPATIBLE
version=$version

[bundle]
format=verity

[image.rootfs]
filename=aludra-system.img
adaptive=block-hash-index
EOF
rm -f "$bundle"
# Small squashfs blocks: an adaptive update fetches whole blocks
rauc bundle --cert="$cert" --key="$key" --mksquashfs-args="-comp xz -b 64K" "$content" "$bundle"
[ -n "${KEYRING:-}" ] || exit 0
# Checked as a device checks it: the keyring with the options of the device (CRL, purpose)
{
    printf '[system]\ncompatible=%s\nbootloader=noop\n\n[keyring]\npath=%s\n' "$COMPATIBLE" \
        "$(cd "$(dirname "$KEYRING")" && pwd)/$(basename "$KEYRING")"
    sed -n '/^\[keyring\]/,/^$/p' "$SYSTEM_CONF" | grep '^check-'
} > "$content/check.conf"
rauc --conf="$content/check.conf" info "$bundle" >/dev/null ||
    { rm -f "$bundle"; echo "error: a device would refuse $bundle" >&2; exit 1; }
