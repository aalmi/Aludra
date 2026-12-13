#!/bin/bash
# Writes the system built by build/build.sh (MODE=stick) to a USB stick and sets up the photo
# volume ALUDRA on the rest of it. macOS only (diskutil).
#
# Usage: sudo ./write-stick.sh <disk> [sealed] [install]
#   <disk>     the stick as diskutil names it, for example disk4 (see: diskutil list external)
#   sealed     the sealed system of build/run.sh sealed (out/aludra-stick-head.img: efi,
#              system-a, a placeholder for system-b, data, then ALUDRA as the fifth partition).
#              Without it the system with one system partition (out/stick-head.img).
#   install    arms the stick: starting the tablet from it erases the tablet's internal storage
#              (Windows) and installs the system there (aludra-install.txt on ALUDRA). The
#              installer of the sealed system erases a tablet that holds Aludra only with a
#              backup of it on the stick (rootfs/usr/local/bin/aludra-backup, which arms the
#              stick itself) or with aludra-no-backup.txt on ALUDRA.
#
# The whole stick is overwritten. Before anything is written the script shows name and size of
# the disk and goes on only when its name is typed again. It refuses disks that are internal,
# not connected over USB, not removable, a disk image, or too small. A stick written by this
# script before keeps its photos: the photo volume is formatted only when it is not already there
# in the same place. A stick the script wrote before the volume was renamed to ALUDRA keeps its
# photos and its name FOTOS. The device reads both names.
#
# The system image fits sticks of any size: its partition table is made for the size of the
# disk it was built for, so the script moves the end of the table to the end of this stick and
# lets the photo volume fill everything behind the system.
set -euo pipefail
export LC_ALL=C

DISK=${1:-}
WORDS=("${@:2}")
ARM=""
KIND=""
HERE=$(cd "$(dirname "$0")" && pwd)
HEAD="$HERE/out/stick-head.img"
TEMPLATE="$HERE/card-template"
RAW=/dev/r$DISK
SECTOR=512
# GPT as build.sh writes it with sfdisk: 128 entries of 128 bytes, ALUDRA is the third entry (the
# sealed system: the fifth), and diskutil names it after its number
TABLE_SECTORS=32
PHOTO_ENTRY=2
MIN_PHOTO_BYTES=$((1024 * 1024 * 1024))
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

fail() {
    echo "STOPPED: $*" >&2
    exit 1
}

# le <bytes> <number>: the number as that many bytes, least significant first
le() {
    local count=$1 value=$2 i
    for ((i = 0; i < count; i++)); do
        # shellcheck disable=SC2059 # the format is the escape sequence of one byte
        printf "\\x$(printf %02x $((value & 255)))"
        value=$((value >> 8))
    done
}

# put <file> <offset> <bytes> <number>: write a little-endian number into a file
put() {
    le "$3" "$4" | dd of="$1" bs=1 seek="$2" conv=notrunc 2>/dev/null
}

# get <file> <offset>: read an unsigned 64-bit little-endian number
get() {
    od -An -v -t u8 -j "$2" -N 8 "$1" | tr -d ' '
}

# crc <file> <offset> <length>: CRC-32 as GPT uses it (the one of zip and Ethernet)
crc() {
    tail -c "+$(($2 + 1))" "$1" | head -c "$3" | cksum -o 3 | cut -d ' ' -f 1
}

# info <disk> <field>: one field of diskutil info, or nothing. Never a failure: diskutil fails
# for a disk that is not there, and under pipefail that would end the script without a word.
info() {
    local text
    text=$(diskutil info "$1" 2>/dev/null) || return 0
    printf '%s\n' "$text" | sed -n "s|^ *$2: *||p" | head -n 1
}

usage() {
    echo "Usage: sudo $0 <disk> [sealed] [install]"
    echo "External disks of this Mac:"
    diskutil list external physical || true
    exit 1
}

# check_arguments: the disk, then each of the words sealed and install at most once
check_arguments() {
    local word
    [[ "$DISK" =~ ^disk[0-9]+$ ]] || usage
    for word in ${WORDS[@]+"${WORDS[@]}"}; do
        case "$word" in
            install) [ -z "$ARM" ] || usage; ARM=install ;;
            sealed) [ -z "$KIND" ] || usage; KIND=sealed ;;
            *) usage ;;
        esac
    done
    if [ "$KIND" = sealed ]; then
        HEAD="$HERE/out/aludra-stick-head.img"
        PHOTO_ENTRY=4
    fi
    PHOTO_PART=${DISK}s$((PHOTO_ENTRY + 1))
    [ "$(id -u)" = 0 ] || fail "start the script with sudo"
    [ -f "$HEAD" ] || fail "$HEAD is missing: build the stick image first (README.md)"
}

# check_disk: refuse every disk that is not a removable USB stick big enough for the system
check_disk() {
    local whole protocol location removable block bytes
    whole=$(info "$DISK" Whole)
    [ -n "$whole" ] || fail "there is no disk $DISK (diskutil list external)"
    [ "$whole" = Yes ] || fail "$DISK is a partition, not a whole disk"
    [ "$(info "$DISK" Virtual)" != Yes ] || fail "$DISK is a disk image, not a stick"
    protocol=$(info "$DISK" Protocol)
    location=$(info "$DISK" "Device Location")
    removable=$(info "$DISK" "Removable Media")
    [ "$protocol" = USB ] || fail "$DISK is not connected over USB ($protocol)"
    [ "$location" != Internal ] && [ "$(info "$DISK" Internal)" != Yes ] ||
        fail "$DISK is an internal disk"
    [ "$removable" = Removable ] || fail "$DISK is not a removable medium ($removable)"
    block=$(info "$DISK" "Device Block Size" | cut -d ' ' -f 1)
    [ "$block" = "$SECTOR" ] || fail "$DISK has blocks of $block bytes, but only $SECTOR is supported"
    bytes=$(info "$DISK" "Disk Size" | sed -n 's/.*(\([0-9]*\) Bytes).*/\1/p')
    [ -n "$bytes" ] || fail "the size of $DISK is unknown"
    [ "$bytes" -ge $(($(wc -c < "$HEAD") + MIN_PHOTO_BYTES)) ] ||
        fail "$DISK is too small: the system needs $(($(wc -c < "$HEAD") / 1000000)) MB plus 1 GB for photos"
    SECTORS=$((bytes / SECTOR))
}

# disk_identity: what tells this disk from another one plugged in under the same name
disk_identity() {
    info "$DISK" "Device / Media Name"
    info "$DISK" "Disk Size"
    info "$DISK" "Disk / Partition UUID"
}

# confirm: show what will be erased. Go on only when the name of the disk is typed again. The
# question may wait long: before anything is written the disk is looked at again, so that a
# stick pulled meanwhile and another disk under its name are not erased.
confirm() {
    local answer seen
    seen=$(disk_identity)
    echo
    echo "THE WHOLE DISK WILL BE ERASED:"
    echo "  $DISK  $(info "$DISK" "Device / Media Name")  $(info "$DISK" "Disk Size" | cut -d '(' -f 1)"
    diskutil list "$DISK" | sed -n '3,$p'
    echo "  It gets: $(basename "$HEAD") ($(($(wc -c < "$HEAD") / 1000000)) MB), ALUDRA on the rest."
    [ "$ARM" != install ] ||
        echo "  install: starting a tablet from this stick ERASES THE TABLET (Windows) and installs the system."
    printf 'Type %s to go on, anything else stops: ' "$DISK"
    read -r answer || answer=""
    [ "$answer" = "$DISK" ] || fail "nothing was written"
    check_disk
    [ "$(disk_identity)" = "$seen" ] || fail "$DISK is another disk now, nothing was written"
}

# make_table: the first sectors of the image (protective MBR, GPT header and entries) with the
# table stretched to this stick, and its backup copy for the last sectors (gpt-end)
make_table() {
    local table=$WORK/gpt last entries header lba_used
    dd if="$HEAD" of="$table" bs="$SECTOR" count=$((2 + TABLE_SECTORS)) 2>/dev/null
    [ "$(dd if="$table" bs=1 skip=512 count=8 2>/dev/null)" = "EFI PART" ] ||
        fail "$HEAD holds no GPT - build it again (MODE=stick)"
    [ "$(get "$table" 584)" = 2 ] || fail "$HEAD: unexpected place of the partition entries"
    head_name "$table"
    last=$((SECTORS - 1))
    lba_used=$((last - 1 - TABLE_SECTORS))
    entries=$((2 * SECTOR))
    header=$SECTOR
    put "$table" $((entries + PHOTO_ENTRY * 128 + 40)) 8 "$lba_used"
    # protective MBR: the one partition covers the whole disk (at most what 32 bits can say)
    put "$table" $((446 + 12)) 4 $((last > 0xFFFFFFFF ? 0xFFFFFFFF : last))
    put "$table" $((header + 32)) 8 "$last"
    put "$table" $((header + 48)) 8 "$lba_used"
    put "$table" $((header + 88)) 4 "$(crc "$table" "$entries" $((TABLE_SECTORS * SECTOR)))"
    seal "$table" "$header"
    # backup: the entries, then a header that points the other way
    dd if="$table" of="$WORK/gpt-end" bs="$SECTOR" skip=2 count="$TABLE_SECTORS" 2>/dev/null
    dd if="$table" bs="$SECTOR" skip=1 count=1 2>/dev/null >> "$WORK/gpt-end"
    header=$((TABLE_SECTORS * SECTOR))
    put "$WORK/gpt-end" $((header + 24)) 8 "$last"
    put "$WORK/gpt-end" $((header + 32)) 8 1
    put "$WORK/gpt-end" $((header + 72)) 8 $((last - TABLE_SECTORS))
    seal "$WORK/gpt-end" "$header"
}

# head_name <table>: only ALUDRA is stretched, whatever the image holds. A head with FOTOS is an
# older build: its system looks only for FOTOS and would find no photo volume on a new stick.
head_name() {
    local name
    # the whole name field of the entry (36 UTF-16 characters), so that ALUDRAX is no ALUDRA
    name=$(dd if="$1" bs=1 skip=$((2 * SECTOR + PHOTO_ENTRY * 128 + 56)) count=72 2>/dev/null |
        tr -d '\0')
    case "$name" in
        ALUDRA) ;;
        FOTOS) fail "$HEAD was built before the photo volume was renamed to ALUDRA, build it again" ;;
        *) fail "$HEAD: partition $((PHOTO_ENTRY + 1)) is not ALUDRA" ;;
    esac
}

# seal <file> <offset of a GPT header>: write the checksum of the header
seal() {
    put "$1" $(($2 + 16)) 4 0
    put "$1" $(($2 + 16)) 4 "$(crc "$1" "$2" 92)"
}

# photo_name: is the volume of the stick a photo volume, ALUDRA or FOTOS of a stick written
# before the rename? Such a one keeps its name.
photo_name() {
    case "$(info "$PHOTO_PART" "Volume Name")" in ALUDRA|FOTOS) ;; *) return 1 ;; esac
}

# photos_in_place: is the stick's photo volume where the new table puts it? Then it stays.
photos_in_place() {
    local old=$WORK/old entry=$((2 * SECTOR + PHOTO_ENTRY * 128))
    photo_name || return 1
    dd if="$RAW" of="$old" bs="$SECTOR" count=$((2 + TABLE_SECTORS)) 2>/dev/null || return 1
    [ "$(get "$old" $((entry + 32)))" = "$(get "$WORK/gpt" $((entry + 32)))" ] &&
        [ "$(get "$old" $((entry + 40)))" = "$(get "$WORK/gpt" $((entry + 40)))" ]
}

# disarm: the install trigger of an earlier run goes before anything is written. Otherwise a run
# without install that stops halfway (an error, Ctrl-C) leaves a stick with the trigger that wipes
# the tablet it is started on. A photo volume that is kept has to lose it. Any other is formatted
# later.
disarm() {
    local volume
    photo_name || return 0
    if diskutil mount "$PHOTO_PART" >/dev/null 2>&1; then volume=$(info "$PHOTO_PART" "Mount Point"); fi
    if [ -z "${volume:-}" ] || [ ! -d "$volume" ]; then
        [ "$1" != keep ] || fail "the photo volume cannot be mounted to remove an install trigger on it"
        return 0
    fi
    rm -f "$volume/aludra-install.txt" "$volume/INSTALLIEREN.txt"
    sync
}

write_stick() {
    local megabytes
    megabytes=$(($(wc -c < "$HEAD") / 1048576))
    diskutil unmountDisk force "$DISK" >/dev/null
    echo "== Writing the system ($megabytes MB, a few minutes)"
    dd if="$HEAD" of="$RAW" bs=1048576 conv=notrunc status=progress
    dd if="$WORK/gpt" of="$RAW" bs="$SECTOR" conv=notrunc 2>/dev/null
    dd if="$WORK/gpt-end" of="$RAW" bs="$SECTOR" seek=$((SECTORS - 1 - TABLE_SECTORS)) \
        conv=notrunc 2>/dev/null
    sync
    # macOS reads the new table at once and mounts what it finds (the boot partition). It may write to
    # it while the stick is read back, and the comparison would report a stick that is fine.
    diskutil unmountDisk force "$DISK" >/dev/null || true
    echo "== Reading it back"
    same "$WORK/gpt" 0 && same "$WORK/gpt-end" $((SECTORS - 1 - TABLE_SECTORS)) &&
        [ "$(dd if="$RAW" bs=1048576 skip=1 count=$((megabytes - 1)) 2>/dev/null | shasum -a 256)" = \
            "$(dd if="$HEAD" bs=1048576 skip=1 2>/dev/null | shasum -a 256)" ] ||
        fail "what was read back differs from what was written, the stick may be broken"
    echo "   Same as written."
    diskutil unmountDisk force "$DISK" >/dev/null || true
}

# same <file> <sector>: does the stick hold this file from that sector on?
same() {
    [ "$(dd if="$RAW" bs="$SECTOR" skip="$2" count=$(($(wc -c < "$1") / SECTOR)) 2>/dev/null |
        shasum -a 256)" = "$(shasum -a 256 < "$1")" ]
}

# wait_for_partition: macOS reads the new table on its own. Wait until it shows the photo volume
wait_for_partition() {
    local tries=0
    until [ -n "$(info "$PHOTO_PART" Whole)" ]; do
        tries=$((tries + 1))
        [ "$tries" -le 30 ] || fail "macOS does not show the photo partition $PHOTO_PART"
        sleep 1
    done
}

# photo_volume <keep|new>: mount the photo volume or format it as ALUDRA. Set VOLUME to where it
# is mounted
photo_volume() {
    if [ "$1" = keep ]; then
        echo "== The photo volume $(info "$PHOTO_PART" "Volume Name") stays as it was (with its photos)"
        diskutil mount "$PHOTO_PART" >/dev/null
    else
        echo "== Formatting the photo volume ALUDRA (exFAT)"
        diskutil eraseVolume ExFAT ALUDRA "$PHOTO_PART" >/dev/null
    fi
    VOLUME=$(info "$PHOTO_PART" "Mount Point")
    [ -d "$VOLUME" ] || fail "the photo volume is not mounted"
}

# card_files: the Wi-Fi file of an own build (card-template/README.md) unless the stick has one
# (wlan.txt is its name from the first version, read by the device as well). The install
# trigger only with install. Notes of an earlier installation go
card_files() {
    if [ ! -e "$VOLUME/aludra-wifi.txt" ] && [ ! -e "$VOLUME/wlan.txt" ] &&
        [ -e "$TEMPLATE/aludra-wifi.txt" ]; then
        cp "$TEMPLATE/aludra-wifi.txt" "$VOLUME/"
        echo "== Wi-Fi file copied: aludra-wifi.txt"
    fi
    rm -f "$VOLUME/aludra-install.txt" "$VOLUME/aludra-installed.txt" \
        "$VOLUME/INSTALLIEREN.txt" "$VOLUME/INSTALLIERT.txt"
    if [ "$ARM" = install ]; then
        echo "Beim Start vom Stick wird der interne Speicher des Tablets gelöscht und Aludra installiert." \
            > "$VOLUME/aludra-install.txt"
        echo "== ARMED: starting a tablet from this stick installs the system (Windows is erased)"
    fi
    [ -z "${SUDO_USER:-}" ] || chown "$SUDO_USER" "$VOLUME"/*.txt 2>/dev/null || true
}

main() {
    local photos=new
    check_arguments
    check_disk
    make_table
    confirm
    if photos_in_place; then photos=keep; fi
    disarm "$photos"
    write_stick
    wait_for_partition
    photo_volume "$photos"
    card_files
    diskutil list "$DISK"
    echo "DONE. The volume $(info "$PHOTO_PART" "Volume Name") is in the Finder. Eject it there before unplugging the stick."
}

main
