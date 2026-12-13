#!/bin/bash
# Builds the sealed system (docs/updates.md) from the image root build.sh prepared,
# and the image to install it from. Called by build.sh with MODE=sealed, in the build container,
# after build/initrd.sh made the start image.
#
# Usage: sealed.sh <project dir> <work dir> <out dir> <kernel version>
#   <work dir>/root is the image root of build.sh. It is not changed: the sealed system is an
#   overlay over it (<work dir>/sealed/root), so a later build of the image with one system
#   partition inherits nothing of the sealed one.
#   <out dir>/aludra-system.img   the system: ext4, read-only, reproducible, the hash tree of
#                                   dm-verity behind the file system (what an update will carry)
#   <out dir>/aludra-system.roothash  its root hash
#   <out dir>/aludra-install.img  the partitions efi, system-a, system-b and data, then ALUDRA:
#                                   started in a VM as it is
#   <out dir>/aludra-stick-head.img  the same without the room of system-b, up to the end of
#                                   data: write-stick.sh <disk> sealed puts it on a stick and
#                                   stretches ALUDRA to the end of the stick, to install a tablet
#
# Partitions by number (GRUB counts on it, build/grub.sh): 1 efi, 2 system-a, 3 system-b, 4 data.
set -euo pipefail

SRC=${1:?usage: sealed.sh <project dir> <work dir> <out dir> <kernel version>}
W=${2:?} OUT=${3:?} KVER=${4:?}
R=$W/root
D=$W/sealed
S=$D/root
ESP_MIB=128
SLOT_MIB=4096
# The file system of the system, the hash tree comes behind it (about 25 MiB at this size). Fixed,
# not fitted to the content: the same layout version after version keeps the updates small.
SYSTEM_MIB=3072
DATA_MIB=256
FOTOS_MIB=64
# system-b on the stick: a placeholder that keeps the numbers of the partitions, which GRUB counts
# on. The installer makes the slot on the tablet.
STICK_SLOT_B_MIB=1
HASH_OFFSET=$((SYSTEM_MIB * 1024 * 1024))
# Fixed names, so that the same input gives the same system bit for bit (SOURCE_DATE_EPOCH, set
# by build.sh, fixes every time stamp mke2fs writes).
SYSTEM_UUID=f07a5ea1-5157-4e00-8000-000000000001
DATA_UUID=f07a5ea1-da7a-4e00-8000-000000000002
VERITY_UUID=f07a5ea1-7e51-4e00-8000-000000000003
VERITY_SALT=f07a5ea1f07a5ea1f07a5ea1f07a5ea1f07a5ea1f07a5ea1f07a5ea1f07a5ea1
LINUX=0FC63DAF-8483-4772-8E79-3D69D8477DE4

# verity_bytes <data bytes>: the size of the hash tree veritysetup writes for that much data
# (4 KiB blocks, SHA-256: 128 hashes per block, level by level, and one block for its header).
verity_bytes() {
    blocks=$(($1 / 4096)) total=1
    while [ "$blocks" -gt 1 ]; do
        blocks=$(((blocks + 127) / 128))
        total=$((total + blocks))
    done
    echo $((total * 4096))
}
SYSTEM_BYTES=$((HASH_OFFSET + $(verity_bytes "$HASH_OFFSET")))

# Mounts a fresh overlay over the image root at $S, with the packages only the sealed system has
# (build/sealed-packages.sh) between the two.
open_overlay() {
    close_overlay
    rm -rf "$D/upper" "$D/overlay-work"
    mkdir -p "$D/upper" "$D/overlay-work" "$S"
    mount -t overlay overlay \
        -o "lowerdir=$W/sealed-packages/layer:$R,upperdir=$D/upper,workdir=$D/overlay-work" "$S"
}

close_overlay() {
    umount -lf "$S" 2>/dev/null || true
}

# What the image with one system partition brings and the sealed one does without: its start
# images and boot loaders, the bind mount of the data area (here a partition of its own, which the
# start image mounts), and the files of the data area (they go onto the partition data).
without_the_old_layout() {
    rm -f "$S/vmlinuz" "$S/initrd.img" "$S"/boot/initrd.img-* "$S/usr/local/share/aludra/initrd-normal"
    rm -rf "$S/usr/local/share/aludra/efi"
    chroot "$S" systemctl disable srv-aludra.mount >/dev/null
    # It keeps the console font of the keyboard layout in /etc, which the sealed system cannot
    # write, and fails. The tablet has no console to set up: the display owns the screen.
    chroot "$S" systemctl mask console-setup.service >/dev/null
    rm -f "$S/etc/systemd/system/srv-aludra.mount"
    find "$S/srv/aludra" -mindepth 1 -delete
}

# What the device keeps of its own lies on the data area. The sealed system points there
# (docs/updates.md). The machine ID is handed on by the start image (90aludra).
pointing_to_the_data_area() {
    ln -sfn /srv/aludra/time-zone/localtime "$S/etc/localtime"
    ln -sfn /srv/aludra/time-zone/timezone "$S/etc/timezone"
    for kind in rsa ecdsa ed25519; do
        for end in "" .pub; do
            ln -sfn "/srv/aludra/ssh/ssh_host_${kind}_key$end" "$S/etc/ssh/ssh_host_${kind}_key$end"
        done
    done
    [ ! -s "$S/etc/machine-id" ] || { echo "ERROR: the image carries a machine ID"; exit 1; }
}

# What updates of this system need (docs/updates.md): the keys it trusts (from
# build/sealed/rootfs, checked), and when a release build names them its version (SYSTEM_VERSION,
# the version its bundle carries too) and the address of its update channels (UPDATE_SOURCE).
update_settings() {
    bash "$SRC/build/check-update-keys.sh" "$S/usr/local/share/aludra/rauc"
    if [ -n "${SYSTEM_VERSION:-}" ]; then
        printf '%s\n' "$SYSTEM_VERSION" | grep -Eqx '[0-9A-Za-z.+~-]{1,64}' ||
            { echo "ERROR: SYSTEM_VERSION is letters, digits and . + ~ - (at most 64)"; exit 1; }
        printf '%s\n' "$SYSTEM_VERSION" > "$S/usr/local/share/aludra/system-version"
    fi
    if [ -n "${UPDATE_SOURCE:-}" ]; then
        printf '%s\n' "$UPDATE_SOURCE" | grep -Eqx 'https?://[^[:space:]]+' ||
            { echo "ERROR: UPDATE_SOURCE is an address of the web"; exit 1; }
        printf '%s\n' "$UPDATE_SOURCE" > "$S/usr/local/share/aludra/update-source"
    fi
}

sealed_layout() {
    without_the_old_layout
    pointing_to_the_data_area
    # The files only the sealed system has, readable for everyone whatever the checkout made of
    # them, programs executable. The health report starts with every start (update/health.py).
    (cd "$SRC/build/sealed/rootfs" && find . -type f) | while IFS= read -r file; do
        mode=644
        # by the mode bits: root may execute anything on the shared folder of Docker Desktop
        [ -z "$(find "$SRC/build/sealed/rootfs/$file" -perm -u=x)" ] || mode=755
        install -D -m "$mode" "$SRC/build/sealed/rootfs/$file" "$S/$file"
    done
    chroot "$S" systemctl enable aludra-health.service aludra-update-check.timer >/dev/null
    update_settings
    cat > "$S/etc/fstab" <<EOF
/dev/mapper/root  /     ext4   ro,noatime  0 0
tmpfs             /tmp  tmpfs  nosuid,nodev,size=128m  0 0
tmpfs             /var  tmpfs  mode=0755,nosuid,nodev,size=96m  0 0
EOF
    cp "$W/initrd-sealed/initrd.img" "$S/boot/initrd.img"
    ln -sfn "vmlinuz-$KVER" "$S/boot/vmlinuz"
    # What the installer copies onto a tablet (aludra-install, install-sealed.sh), and the format
    # of a backup it can put back (aludra-backup reads it from the stick before it saves)
    printf 'SYSTEM_BYTES=%s\nHASH_OFFSET=%s\nBACKUP_FORMAT=1\n' "$SYSTEM_BYTES" "$HASH_OFFSET" \
        > "$S/usr/local/share/aludra/sealed.env"
    rm -rf "$D/efi"
    bash "$SRC/build/grub.sh" --sealed "$D/efi" "$S/boot" "$HASH_OFFSET"
    cp -R "$D/efi" "$S/usr/local/share/aludra/efi"
}

# The data area of the stick: what build.sh and access.sh put below /srv/aludra (the first
# settings, the Wi-Fi of an own build). The system itself carries none of it, so a reset of the
# data area leaves a tablet without any settings.
data_image() {
    rm -f "$D/data.img"
    truncate -s "${DATA_MIB}M" "$D/data.img"
    mke2fs -q -t ext4 -L data -U "$DATA_UUID" -E "hash_seed=$DATA_UUID" \
        -O ^orphan_file,^metadata_csum_seed -d "$R/srv/aludra" "$D/data.img"
}

# The system: no journal (it is never written), no reserved blocks, every block checked by
# dm-verity. Prints the root hash.
system_image() {
    rm -f "$D/system.img"
    truncate -s "${SYSTEM_MIB}M" "$D/system.img"
    mke2fs -q -t ext4 -L aludra -U "$SYSTEM_UUID" -E "hash_seed=$SYSTEM_UUID" -m 0 \
        -O ^has_journal,^orphan_file,^metadata_csum_seed -d "$S" "$D/system.img"
    veritysetup format --hash-offset="$HASH_OFFSET" --data-blocks=$((HASH_OFFSET / 4096)) \
        --salt="$VERITY_SALT" --uuid="$VERITY_UUID" "$D/system.img" "$D/system.img" |
        sed -n 's/^Root hash:[[:space:]]*//p'
    [ "$(stat -c %s "$D/system.img")" = "$SYSTEM_BYTES" ] ||
        { echo "ERROR: the system is not $SYSTEM_BYTES bytes long" >&2; exit 1; }
}

# The EFI partition: GRUB, and grubenv with the root hash. Slot A is good, slot B holds nothing
# yet (build/grub.sh, RAUC's names). ALUDRA_STICK=1 only here: the installer writes a grubenv
# without it onto the tablet.
esp_image() {
    rm -f "$D/esp.img" "$D/grubenv"
    truncate -s "${ESP_MIB}M" "$D/esp.img"
    mkfs.vfat -F 32 -i 46524254 -n FRBOOT "$D/esp.img" >/dev/null
    mmd -i "$D/esp.img" ::/EFI ::/EFI/BOOT
    mcopy -i "$D/esp.img" "$D/efi/bootia32.efi" ::/EFI/BOOT/BOOTIA32.EFI
    mcopy -i "$D/esp.img" "$D/efi/bootx64.efi" ::/EFI/BOOT/BOOTX64.EFI
    grub-editenv "$D/grubenv" create
    grub-editenv "$D/grubenv" set "ORDER=A B" A_OK=1 A_TRY=0 B_OK=0 B_TRY=0 "A_ROOTHASH=$1" \
        ALUDRA_STICK=1
    mcopy -i "$D/esp.img" "$D/grubenv" ::/EFI/BOOT/grubenv
}

# The photo partition, as a stick or a VM gets it: sample pictures, the trigger on request and,
# in an own build, the Wi-Fi file of the builder (card-template/README.md).
fotos_image() {
    rm -f "$D/fotos.img"
    truncate -s "${FOTOS_MIB}M" "$D/fotos.img"
    mkfs.vfat -F 32 -i 464f544f -n ALUDRA "$D/fotos.img" >/dev/null
    for i in 1 2 3; do
        convert -size 1920x1200 "gradient:hsl($((i * 90)),60%,35%)-black" -font DejaVu-Sans -gravity center \
            -fill white -pointsize 120 -annotate 0 "Testbild $i" "$D/test$i.jpg"
        mcopy -i "$D/fotos.img" "$D/test$i.jpg" ::/
    done
    if [ "${PUBLIC:-0}" = 0 ] && [ -f "$SRC/card-template/aludra-wifi.txt" ]; then
        mcopy -i "$D/fotos.img" "$SRC/card-template/aludra-wifi.txt" ::/
    fi
    if [ "${INSTALL_TRIGGER:-0}" = 1 ]; then
        echo ja > "$D/aludra-install.txt"
        mcopy -i "$D/fotos.img" "$D/aludra-install.txt" ::/
    fi
}

# The install image: partitions in the order GRUB counts them, each written at its place.
install_image() {
    image=$OUT/aludra-install.img
    rm -f "$image"
    truncate -s $(((1 + ESP_MIB + 2 * SLOT_MIB + DATA_MIB + FOTOS_MIB + 1) * 1024 * 1024)) "$image"
    sfdisk -q "$image" <<EOF
label: gpt
label-id: F07A5EA1-0000-4000-8000-000000000000
start=1MiB, size=${ESP_MIB}MiB, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name=efi, uuid=F07A5EA1-0001-4000-8000-000000000001
size=${SLOT_MIB}MiB, type=$LINUX, name=system-a, uuid=F07A5EA1-0002-4000-8000-000000000002
size=${SLOT_MIB}MiB, type=$LINUX, name=system-b, uuid=F07A5EA1-0003-4000-8000-000000000003
size=${DATA_MIB}MiB, type=$LINUX, name=data, uuid=F07A5EA1-0004-4000-8000-000000000004
size=${FOTOS_MIB}MiB, type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7, name=ALUDRA, uuid=F07A5EA1-0005-4000-8000-000000000005
EOF
    at=1
    for part in esp:$ESP_MIB system:$SLOT_MIB "":$SLOT_MIB data:$DATA_MIB fotos:$FOTOS_MIB; do
        name=${part%%:*}
        [ -z "$name" ] || dd if="$D/$name.img" of="$image" bs=1M seek="$at" conv=notrunc,sparse status=none
        at=$((at + ${part#*:}))
    done
    sfdisk -l "$image"
}

# The head of a stick: the install image with a placeholder for system-b, cut after data. ALUDRA
# stays in the table as the fifth partition, write-stick.sh moves its end to the end of the stick.
stick_head() {
    image=$D/stick.img
    rm -f "$image"
    truncate -s $(((1 + ESP_MIB + SLOT_MIB + STICK_SLOT_B_MIB + DATA_MIB + FOTOS_MIB + 1) * 1024 * 1024)) "$image"
    sfdisk -q "$image" <<EOF
label: gpt
label-id: F07A5EA1-0000-4000-8000-000000000000
start=1MiB, size=${ESP_MIB}MiB, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name=efi, uuid=F07A5EA1-0001-4000-8000-000000000001
size=${SLOT_MIB}MiB, type=$LINUX, name=system-a, uuid=F07A5EA1-0002-4000-8000-000000000002
size=${STICK_SLOT_B_MIB}MiB, type=$LINUX, name=system-b, uuid=F07A5EA1-0003-4000-8000-000000000003
size=${DATA_MIB}MiB, type=$LINUX, name=data, uuid=F07A5EA1-0004-4000-8000-000000000004
size=${FOTOS_MIB}MiB, type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7, name=ALUDRA, uuid=F07A5EA1-0005-4000-8000-000000000005
EOF
    at=1
    for part in esp:$ESP_MIB system:$SLOT_MIB "":$STICK_SLOT_B_MIB data:$DATA_MIB; do
        name=${part%%:*}
        [ -z "$name" ] || dd if="$D/$name.img" of="$image" bs=1M seek="$at" conv=notrunc,sparse status=none
        at=$((at + ${part#*:}))
    done
    rm -f "$OUT/aludra-stick-head.img"
    dd if="$image" of="$OUT/aludra-stick-head.img" bs=1M count="$at" conv=sparse status=none
    rm -f "$image"
}

mkdir -p "$D" "$OUT"
# The work files of the image with one system partition are made anew by every build of it.
rm -f "$W/disk.img" "$W/root.img" "$W/esp.img"
trap close_overlay EXIT
open_overlay
sealed_layout
data_image
roothash=$(system_image)
close_overlay
echo "System: $SYSTEM_BYTES bytes, root hash $roothash"
esp_image "$roothash"
fotos_image
install_image
stick_head
cp --sparse=always "$D/system.img" "$OUT/aludra-system.img"
echo "$roothash" > "$OUT/aludra-system.roothash"
echo "DONE: $OUT/aludra-install.img, $OUT/aludra-stick-head.img, $OUT/aludra-system.img"
