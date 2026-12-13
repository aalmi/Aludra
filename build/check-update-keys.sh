#!/bin/bash
# Checks the keys of updates a sealed system is to carry (docs/updates.md): the root
# certificate of the project and its CRL (build/update-keys.sh makes them). Called by
# build/sealed.sh on build/sealed/rootfs/usr/local/share/aludra/rauc of the system.
#
# Usage: build/check-update-keys.sh <dir>
#   none there    a system that takes bundles of an own certificate only (the developer option),
#                 refused with PUBLIC=1: the devices of a public build could never be updated
#   some there    each readable, at least one certificate and one CRL, and none of them may run
#                 out within two years. An expired CRL stops every update (RAUC: "CRL has
#                 expired"), and renewing it needs the root key, which lies offline.
set -euo pipefail

dir=${1:?usage: build/check-update-keys.sh <dir>}
OPENSSL=${OPENSSL:-openssl}
MARGIN_S=$((2 * 366 * 86400))

fail() {
    echo "ERROR: keys of updates: $*" >&2
    exit 1
}

shopt -s nullglob
files=("$dir"/*.pem)
if [ ${#files[@]} = 0 ]; then
    [ "${PUBLIC:-0}" = 0 ] || fail "a public system must carry the root certificate and its CRL"
    echo "Keys of updates: none, the system takes bundles of an own certificate only"
    exit 0
fi
certificates=0 crls=0
for pem in "${files[@]}"; do
    if grep -q -- "-----BEGIN CERTIFICATE-----" "$pem"; then
        "$OPENSSL" x509 -in "$pem" -noout -checkend "$MARGIN_S" >/dev/null ||
            fail "$pem runs out within two years (or cannot be read)"
        certificates=$((certificates + 1))
    fi
    if grep -q -- "-----BEGIN X509 CRL-----" "$pem"; then
        next=$("$OPENSSL" crl -in "$pem" -noout -nextupdate) || fail "$pem cannot be read"
        [ "$(date -u -d "${next#nextUpdate=}" +%s)" -gt "$(($(date -u +%s) + MARGIN_S))" ] ||
            fail "the CRL in $pem runs out within two years: renew it (build/update-keys.sh crl)"
        crls=$((crls + 1))
    fi
done
[ "$certificates" -gt 0 ] && [ "$crls" -gt 0 ] || fail "$dir needs a root certificate and its CRL"
echo "Keys of updates: $certificates certificate(s), $crls CRL(s)"
