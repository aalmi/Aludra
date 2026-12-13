#!/bin/bash
# Makes and keeps the keys that sign updates (docs/updates.md): a root key, kept offline,
# which issues signing keys and revokes them, and the signing key that signs every bundle
# (build/bundle.sh). The device trusts only the root certificate, so a new signing key every five
# years changes nothing on it. The same script serves the publisher, an owner who builds his own
# systems (the developer option) and the tests, which make throwaway keys with it.
#
# Usage: build/update-keys.sh root <dir> <name>     root key, root certificate, empty CRL
#        build/update-keys.sh signing <dir> <name>  signing key and certificate, issued by the root
#        build/update-keys.sh revoke <dir> <cert>   revoke a signing certificate, then a new CRL
#        build/update-keys.sh crl <dir>             a new CRL with what is revoked so far
#
# <dir> holds everything: root.key (encrypted with a passphrase), root.pem and root.crl.pem
# (public: they go into the system, build/sealed/rootfs/usr/local/share/aludra/rauc), the list
# of what the root issued (db/), and signing-<name>.key and .pem. The passphrase is asked for, or
# taken from ALUDRA_ROOT_PASSPHRASE (tests). Needs OpenSSL 3 or newer (OPENSSL=<program> picks
# one: macOS ships LibreSSL, which cannot backdate a CRL).
#
# Every date of validity starts on 1 January 2000: a device whose clock fell back still accepts a
# bundle. The root lives 30 years, a signing key 5, a CRL as long as the root. An expired
# CRL would stop every update, so it is made anew whenever something is revoked. The name of a
# root ("project", or that of an owner) and a random part make its subject unique: OpenSSL finds
# the CRL of a root by the subject, and an own root beside the project's must not share it.
set -euo pipefail

OPENSSL=${OPENSSL:-openssl}
SINCE=20000101000000Z
ROOT_DAYS=10958
SIGNING_DAYS=1827
CRL_DAYS=10958

fail() {
    echo "update-keys: $*" >&2
    exit 1
}

usage() {
    fail "usage: build/update-keys.sh root <dir> <name> | signing <dir> <name> | revoke <dir> <cert> | crl <dir>"
}

# pass_in [option]: the passphrase of the root key for OpenSSL (option -passin unless given),
# from the environment when it is set. Else OpenSSL asks.
pass_in() {
    if [ -n "${ALUDRA_ROOT_PASSPHRASE:-}" ]; then
        echo "${1:--passin}" env:ALUDRA_ROOT_PASSPHRASE
    fi
}

# The configuration of `openssl ca` for the root in <dir>: what a signing certificate may do (sign
# code, nothing else: RAUC checks the purpose, check-purpose=codesign in /etc/rauc/system.conf).
write_config() {
    cat > "$1/ca.cnf" <<'EOF'
[ca]
default_ca = root
[root]
dir = .
database = db/index.txt
serial = db/serial
crlnumber = db/crlnumber
new_certs_dir = db
default_md = sha256
policy = any
unique_subject = no
copy_extensions = none
[any]
commonName = supplied
[root_certificate]
basicConstraints = critical,CA:TRUE,pathlen:0
keyUsage = critical,keyCertSign,cRLSign
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid:always
[signing_certificate]
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature
extendedKeyUsage = critical,codeSigning
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid:always
EOF
}

# root_ca <dir> <arguments of openssl ca>: runs openssl ca in <dir> with the root key.
root_ca() {
    local dir=$1
    shift
    # shellcheck disable=SC2046 # pass_in gives two words or none
    (cd "$dir" && "$OPENSSL" ca -batch -config ca.cnf -keyfile root.key $(pass_in) "$@")
}

new_crl() {
    root_ca "$1" -cert root.pem -gencrl -crl_lastupdate "$SINCE" -crldays "$CRL_DAYS" \
        -out root.crl.pem.new 2>/dev/null
    mv "$1/root.crl.pem.new" "$1/root.crl.pem"
    echo "update-keys: $1/root.crl.pem, valid until $("$OPENSSL" crl -in "$1/root.crl.pem" -noout -nextupdate | cut -d= -f2)"
}

make_root() {
    local dir=$1 name=$2
    printf '%s\n' "$name" | grep -Eqx '[a-z0-9-]{1,32}' || fail "a name is a-z, 0-9 and -"
    [ ! -e "$dir/root.key" ] || fail "$dir already holds a root key"
    mkdir -p "$dir/db"
    chmod 700 "$dir"
    write_config "$dir"
    : > "$dir/db/index.txt"
    echo 1000 > "$dir/db/serial"
    echo 1000 > "$dir/db/crlnumber"
    # shellcheck disable=SC2046 # pass_in gives two words or none
    (umask 077 && "$OPENSSL" genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-384 -aes-256-cbc \
        $(pass_in -pass) -out "$dir/root.key")
    # shellcheck disable=SC2046 # as above
    "$OPENSSL" req -new -key "$dir/root.key" $(pass_in) -out "$dir/root.csr" \
        -subj "/CN=Aludra updates root $name $("$OPENSSL" rand -hex 4)"
    root_ca "$dir" -selfsign -in root.csr -extensions root_certificate -startdate "$SINCE" \
        -days "$ROOT_DAYS" -notext -out root.pem 2>/dev/null
    rm "$dir/root.csr"
    new_crl "$dir"
    echo "update-keys: $dir/root.pem, valid until $("$OPENSSL" x509 -in "$dir/root.pem" -noout -enddate | cut -d= -f2)"
}

make_signing() {
    local dir=$1 name=$2
    [ -f "$dir/root.key" ] || fail "$dir holds no root key"
    printf '%s\n' "$name" | grep -Eqx '[a-z0-9-]{1,32}' || fail "a name is a-z, 0-9 and -"
    [ ! -e "$dir/signing-$name.key" ] || fail "$dir already holds signing-$name.key"
    (umask 077 && "$OPENSSL" genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 \
        -out "$dir/signing-$name.key")
    "$OPENSSL" req -new -key "$dir/signing-$name.key" -subj "/CN=Aludra updates signing $name" \
        -out "$dir/signing-$name.csr"
    root_ca "$dir" -cert root.pem -in "signing-$name.csr" -extensions signing_certificate \
        -startdate "$SINCE" -days "$SIGNING_DAYS" -notext -out "signing-$name.pem" 2>/dev/null
    rm "$dir/signing-$name.csr"
    echo "update-keys: $dir/signing-$name.pem, valid until $("$OPENSSL" x509 -in "$dir/signing-$name.pem" -noout -enddate | cut -d= -f2)"
}

version=$("$OPENSSL" version 2>/dev/null || true)
case "$version" in
    "OpenSSL "[3-9].*) ;;
    *) fail "needs OpenSSL 3 or newer, $OPENSSL is: ${version:-missing} (OPENSSL=<program>)" ;;
esac
case "${1:-} $#" in
    "root 3") make_root "$2" "$3" ;;
    "signing 3") make_signing "$2" "$3" ;;
    "revoke 3")
        [ -f "$2/root.key" ] || fail "$2 holds no root key"
        root_ca "$2" -cert root.pem -revoke "$(cd "$(dirname "$3")" && pwd)/$(basename "$3")" 2>/dev/null
        new_crl "$2" ;;
    "crl 2")
        [ -f "$2/root.key" ] || fail "$2 holds no root key"
        new_crl "$2" ;;
    *) usage ;;
esac
