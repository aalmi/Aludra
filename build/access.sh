#!/bin/bash
# Decides what the image knows about its builder: Wi-Fi credentials, SSH key, root password.
# Called by build.sh. A script of its own so that tests can run it against a fake image root.
#
# Usage: access.sh <project directory> <root directory of the image>
#   PUBLIC=0 (default)  own build: the Wi-Fi of card-template/aludra-wifi.txt and
#                       build/authorized_keys go into the image if they exist. Root gets the
#                       console password $ROOT_PW if it is set and no password at all
#                       otherwise (SSH takes keys only).
#   PUBLIC=1            image for publication: neither goes in, even if the file is there,
#                       and the root account is locked, so there is no known password.
# Without an SSH key in the image nobody can log in over SSH, so the SSH server stays off.
#
# build.sh reuses the image root between runs. Whatever is not wanted is therefore removed,
# not just left out: a public build after an own build must not inherit its files, not
# even the hash of the password an earlier build set.
set -euo pipefail

SOURCE=${1:?usage: access.sh <project directory> <image root>}
ROOT=${2:?usage: access.sh <project directory> <image root>}
PUBLIC=${PUBLIC:-0}
WIFI_FILE=card-template/aludra-wifi.txt

case "$PUBLIC" in
    0|1) ;;
    *) echo "ERROR: PUBLIC must be 0 or 1, not '$PUBLIC'" >&2; exit 1 ;;
esac
if [ "$PUBLIC" = 1 ] && [ -n "${ROOT_PW:-}" ]; then
    echo "ERROR: PUBLIC=1 locks the root account, so ROOT_PW cannot be set as well" >&2
    exit 1
fi

# personal <file in the project> <place in the image>: copy it (readable by root only) when
# this is an own build and the file exists. Otherwise make sure the image has none.
personal() {
    if [ "$PUBLIC" = 0 ] && [ -f "$SOURCE/$1" ]; then
        cp "$SOURCE/$1" "$ROOT/$2"
        chmod 600 "$ROOT/$2"
        echo "Personal file in the image: $1"
    else
        rm -f "$ROOT/$2"
    fi
}

# wifi: put the credentials of the builder's Wi-Fi file into the secrets of the image when
# this is an own build and the file exists. Otherwise make sure the image has none. The
# service package inside the image stores them: only it knows the format (secrets.json,
# readable by root only). A new image holds no other secret, so the file goes first.
wifi() {
    handed=$ROOT/tmp/aludra-wifi
    rm -rf "$handed" "$ROOT/srv/aludra/configuration/secrets.json" "$ROOT/etc/aludra/secrets.json"
    if [ "$PUBLIC" = 1 ] || [ ! -f "$SOURCE/$WIFI_FILE" ]; then
        return 0
    fi
    mkdir -p "$handed"
    cp "$SOURCE/$WIFI_FILE" "$handed/"
    stored=0
    chroot "$ROOT" env PYTHONPATH=/usr/local/lib/aludra/service python3 -B -m \
        frame_service.script_support store-wifi /tmp/aludra-wifi /srv/aludra/configuration || stored=$?
    rm -rf "$handed"
    [ "$stored" = 0 ] || { echo "ERROR: $WIFI_FILE holds no usable Wi-Fi" >&2; exit 1; }
    echo "Personal file in the image: $WIFI_FILE"
}

# lock_root: leave root without any password. "passwd --lock" would only put a "!" in front of
# the hash an earlier build set, and that hash could be cracked offline from a published
# image. The field becomes "*", which matches no password. The backup copy the shadow tools
# keep (/etc/shadow-) holds the old hash and goes as well.
lock_root() {
    shadow=$ROOT/etc/shadow
    [ -f "$shadow" ] || { echo "ERROR: $shadow is missing" >&2; exit 1; }
    awk -F: -v OFS=: '$1 == "root" { $2 = "*" } { print }' "$shadow" > "$shadow.new"
    grep -q '^root:\*:' "$shadow.new" || { echo "ERROR: no root entry in $shadow" >&2; exit 1; }
    # cat into the old file keeps its owner and mode (root:shadow, 0640)
    cat "$shadow.new" > "$shadow"
    rm -f "$shadow.new" "$shadow-"
}

# ssh_server on|off: the SSH server runs only when a key lets somebody in.
ssh_server() {
    action=enable
    [ "$1" = on ] || action=disable
    for unit in ssh.service aludra-ssh-host-keys.service; do
        chroot "$ROOT" systemctl "$action" "$unit" >/dev/null
    done
}

mkdir -p "$ROOT/srv/aludra/configuration" "$ROOT/root/.ssh"
chmod 700 "$ROOT/srv/aludra/configuration"
chmod 700 "$ROOT/root/.ssh"
wifi
personal build/authorized_keys root/.ssh/authorized_keys

if [ -n "${ROOT_PW:-}" ]; then
    echo "root:$ROOT_PW" | chroot "$ROOT" chpasswd
    echo "root has the console password ROOT_PW"
else
    lock_root
    echo "root account locked: no password, no hash"
fi
if [ -f "$ROOT/root/.ssh/authorized_keys" ]; then
    ssh_server on
else
    ssh_server off
    echo "No SSH key in the image: SSH server off"
fi
[ "$PUBLIC" = 0 ] || echo "Public image: no personal files"
