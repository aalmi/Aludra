#!/bin/bash
# Builds, signs and verifies a RAUC release bundle (docs/updates.md).
#
# Called both by the GitHub release workflows (.github/workflows/release.yml and
# security-updates.yml) and by the local dry run (build/release-dry-run.sh). Fails before any
# bundle leaves the build if the factory keys are missing or expire within two years, if a device
# would refuse the bundle (KEYRING check in build/bundle.sh), or if the bundle exceeds the 2 GiB
# GitHub Release asset limit.
#
# Usage:
#   build/release_bundle.sh <system.img> <roothash> <version> <factory-keys-dir> <cert> <key> <out>
set -euo pipefail

[ $# = 7 ] || {
    echo "usage: build/release_bundle.sh <system> <roothash> <version> <factory-keys> <cert> <key> <out>" >&2
    exit 1
}
system=$1 roothash=$2 version=$3 factory_keys=$4 cert=$5 key=$6 out=$7
here=$(cd "$(dirname "$0")" && pwd)
MAX_ASSET_BYTES=2147483648

[ -f "$system" ] || { echo "error: system image missing: $system" >&2; exit 1; }
[ -f "$roothash" ] || { echo "error: root hash missing: $roothash" >&2; exit 1; }
[ -d "$factory_keys" ] || { echo "error: factory keys directory missing: $factory_keys" >&2; exit 1; }
[ -f "$cert" ] || { echo "error: signing certificate missing: $cert" >&2; exit 1; }
[ -f "$key" ] || { echo "error: signing key missing: $key" >&2; exit 1; }

PUBLIC=1 bash "$here/check-update-keys.sh" "$factory_keys"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
keyring=$work/factory-keyring.pem
: > "$keyring"
shopt -s nullglob
for pem in "$factory_keys"/*.pem; do
    cat "$pem" >> "$keyring"
    printf '\n' >> "$keyring"
done

KEYRING=$keyring bash "$here/bundle.sh" "$system" "$roothash" "$version" "$cert" "$key" "$out"

size=$(wc -c < "$out" | tr -d ' ')
if [ "$size" -ge "$MAX_ASSET_BYTES" ]; then
    rm -f "$out"
    echo "error: bundle $out is $size bytes (GitHub Release asset limit is $MAX_ASSET_BYTES)" >&2
    exit 1
fi

echo "Release bundle ready: $out ($size bytes)"
sha256sum "$out"
