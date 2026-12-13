#!/bin/bash
# Local dry run of the release without GitHub or network traffic.
#
# Runs the exact scripts the GitHub workflows call (.github/workflows/release.yml and
# .github/workflows/security-updates.yml) against throwaway keys from build/update-keys.sh,
# builds signed RAUC bundles and channel files (beta.json, stable.json), simulates a Debian
# security update and 3-day auto-promotion, and runs the device side (update/trust.py,
# update/check.py, update/versions.py, update/pre-install) with real RAUC and OpenSSL 3.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/.." && pwd)

has_tools() {
    command -v rauc >/dev/null 2>&1 &&
        command -v mksquashfs >/dev/null 2>&1 &&
        command -v openssl >/dev/null 2>&1 &&
        openssl version | grep -Eq '^OpenSSL [3-9]\.'
}

if ! has_tools; then
    [ -z "${ALUDRA_DRY_RUN_IN_CONTAINER:-}" ] ||
        { echo "error: rauc, mksquashfs and OpenSSL 3 are required" >&2; exit 1; }
    exec "$repo/display/tools/container.sh" env ALUDRA_DRY_RUN_IN_CONTAINER=1 \
        bash /work/build/release-dry-run.sh
fi

work=$(mktemp -d "${TMPDIR:-/tmp}/aludra-release-dry-run.XXXXXX")
trap 'rm -rf "$work"' EXIT

export ALUDRA_ROOT_PASSPHRASE=throwaway-dry-run
now=$(date +%s)

echo "== 1. Throwaway keys (build/update-keys.sh)"
bash "$repo/build/update-keys.sh" root "$work/project" project
bash "$repo/build/update-keys.sh" signing "$work/project" release
bash "$repo/build/update-keys.sh" root "$work/stranger" stranger
bash "$repo/build/update-keys.sh" signing "$work/stranger" release

mkdir -p "$work/factory" "$work/bundles" "$work/channels"
cp "$work/project/root.pem" "$work/factory/aludra-root.pem"
cp "$work/project/root.crl.pem" "$work/factory/aludra-root.crl.pem"

echo "== 2. Signed bundles (build/release_bundle.sh)"
dd if=/dev/urandom of="$work/system.img" bs=1024 count=512 status=none
printf '%064d\n' 0 | tr '0' 'a' > "$work/system.roothash"
bash "$repo/build/release_bundle.sh" "$work/system.img" "$work/system.roothash" "1.3" \
    "$work/factory" "$work/project/signing-release.pem" "$work/project/signing-release.key" \
    "$work/bundles/aludra-1.3.raucb"
bash "$repo/build/release_bundle.sh" "$work/system.img" "$work/system.roothash" "1.3-sec20261201" \
    "$work/factory" "$work/project/signing-release.pem" "$work/project/signing-release.key" \
    "$work/bundles/aludra-1.3-sec20261201.raucb"

echo "== 3. Channels, promotion and release notes (build/release_channels.py)"
python3 -B "$repo/build/release_channels.py" tag-version "v1.3" >/dev/null
python3 -B "$repo/build/release_channels.py" write-beta \
    --channels-dir "$work/channels" --version "1.3" \
    --url "https://example.invalid/aludra-1.3.raucb" --now "$now" >/dev/null
python3 -B "$repo/build/release_channels.py" promote \
    --channels-dir "$work/channels" --version "1.3" --now "$now" >/dev/null
python3 -B "$repo/build/release_channels.py" notes \
    --version "1.3" --tag "v1.3" --repo "example/aludra" --out "$work/notes.md" >/dev/null

echo "== 4. Security check and 3-day auto-promotion (build/release_security.py)"
cat > "$work/packages.txt" <<'EOF'
# Debian trixie, snapshot.debian.org 20261124T000000Z
openssl 3.5.0-1 source openssl 3.5.0-1 built-using
EOF
cat > "$work/Packages" <<'EOF'
Package: openssl
Version: 3.5.0-2+deb13u1
Source: openssl
EOF
echo '{}' > "$work/tracker.json"
python3 -B "$repo/build/release_security.py" check \
    --packages "$work/packages.txt" --channels-dir "$work/channels" \
    --index "$work/Packages" --tracker "$work/tracker.json" --now "$now" >/dev/null
python3 -B "$repo/build/release_channels.py" write-beta --security \
    --channels-dir "$work/channels" --version "1.3-sec20261201" \
    --url "https://example.invalid/aludra-1.3-sec20261201.raucb" --now "$now" >/dev/null
python3 -B "$repo/build/release_channels.py" promote --auto-security \
    --channels-dir "$work/channels" --now $((now + 4 * 86400)) >/dev/null
python3 -B "$repo/build/release_channels.py" refresh \
    --channels-dir "$work/channels" --now $((now + 5 * 86400)) >/dev/null

echo "== 5. Device verification with real RAUC (tests/build/test_release_device.py)"
ALUDRA_IN_TOOLS_CONTAINER=1 python3 -B -m unittest tests.build.test_release tests.build.test_release_device -v
echo "Dry run complete."
