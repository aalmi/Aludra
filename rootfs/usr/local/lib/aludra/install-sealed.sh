# The steps of aludra-install for the sealed system (docs/updates.md), included by it
# (". ") when the running system is one: the image of the sealed system carries sealed.env.
#
# The stick has the partitions the tablet gets: efi, system-a, system-b, data. The system is
# copied as it is, block by block, so it stays sealed: the root hash GRUB gave the running system
# is valid for the copy as well. system-b stays empty until the first update (on the stick it is a
# placeholder of 1 MiB, the slot is made here). The data area of the tablet starts with the
# settings and the Wi-Fi of the stick and nothing else: no machine ID, no SSH keys, no photos, no
# paired devices. The tablet makes its own at its first start.
# Unless the stick carries a backup of the frame the tablet was (aludra-backup, announced by
# aludra-restore.txt): then the data area gets that backup, with photos, settings, Wi-Fi, paired
# devices, machine ID, SSH keys and time zone, and the tablet goes on as the frame it was. An
# announced backup that is not whole and unchanged stops the installation before anything is
# touched, and so does a tablet with Aludra on it but no backup (aludra-no-backup.txt allows it).
# Like the steps of aludra-install, every step runs under "set -e".

SEALED_ENV=/usr/local/share/aludra/sealed.env
# The backup of a frame that is moved to this layout (aludra-backup)
BACKUP=/media/card/aludra-backup
ANNOUNCED=/media/card/aludra-restore.txt
NO_BACKUP=/media/card/aludra-no-backup.txt
RESTORE=0
# What the partitions efi, system-a and system-b take of the tablet, with a MiB to spare
SEALED_FIXED_BYTES=$(((1 + 128 + 4096 + 4096 + 1) * 1048576))
# efi 128 MiB, two slots of 4 GiB, a data area of at least about a gigabyte (find_target)
# shellcheck disable=SC2034 # read by aludra-install
SEALED_MIN_BYTES=10000000000
SEALED_TABLE='label: gpt
start=1MiB, size=128MiB, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name=efi
size=4096MiB, type=0FC63DAF-8483-4772-8E79-3D69D8477DE4, name=system-a
size=4096MiB, type=0FC63DAF-8483-4772-8E79-3D69D8477DE4, name=system-b
type=0FC63DAF-8483-4772-8E79-3D69D8477DE4, name=data'

# kernel_argument <name>: the value GRUB gave the running system for that name.
kernel_argument() {
    tr ' ' '\n' < /proc/cmdline | sed -n "s/^$1=//p" | head -n 1
}

# The new table. Every partition gets a new random UUID, never one of the stick.
partition_sealed() {
    for p in "$TARGET"p*; do [ -e "$p" ] && { umount "$p" 2>/dev/null || true; }; done
    printf '%s\n' "$SEALED_TABLE" | sfdisk --wipe always --wipe-partitions always "$TARGET"
    udevadm settle
    sleep 2
    for number in 1 2 3 4; do [ -b "${TARGET}p$number" ]; done
    mkfs.vfat -F 32 -n FRBOOT "${TARGET}p1"
    mkfs.ext4 -q -F -L data "${TARGET}p4"
}

# What is copied, from what GRUB gave the running system, before anything is touched: the
# partition of the running system (SOURCE_SLOT) and its root hash (ROOTHASH).
sealed_source() {
    # shellcheck source=/dev/null # written by the image build (build/sealed.sh)
    . "$SEALED_ENV"
    slot=$(kernel_argument systemd.verity_root_data | sed 's/^PARTUUID=//' | tr 'A-F' 'a-f')
    [ -n "$slot" ]
    SOURCE_SLOT="/dev/disk/by-partuuid/$slot"
    [ -b "$SOURCE_SLOT" ]
    ROOTHASH=$(kernel_argument roothash)
    printf '%s\n' "$ROOTHASH" | grep -Eqx '[0-9a-f]{64}'
}

# The running system onto system-a, then read back from the internal storage and compared.
copy_system_sealed() {
    dd if="$SOURCE_SLOT" of="${TARGET}p2" bs=1M iflag=count_bytes count="$SYSTEM_BYTES" conv=fsync
    sync
    echo 3 > /proc/sys/vm/drop_caches
    cmp -n "$SYSTEM_BYTES" "$SOURCE_SLOT" "${TARGET}p2"
}

# The data area: the backup of the frame this tablet was (RESTORE=1), or the settings and the
# Wi-Fi of the stick. Then the Wi-Fi file of the card.
data_sealed() {
    mkdir -p /run/target-data
    mount "${TARGET}p4" /run/target-data
    mkdir -p /run/target-data/configuration /run/target-data/photos /run/target-data/thumbs \
        /run/target-data/cache
    chmod 700 /run/target-data/configuration
    if [ "$RESTORE" = 1 ]; then
        restore_backup
    else
        for name in settings.json secrets.json; do
            [ ! -f "/srv/aludra/configuration/$name" ] ||
                cp -p "/srv/aludra/configuration/$name" /run/target-data/configuration/
        done
    fi
    ask_service store-wifi /media/card/ /run/target-data/configuration || [ $? = 3 ]
    sync
    umount /run/target-data
}

# backup_listed: is a backup announced (aludra-restore.txt), and is it all there? Every file of
# it is named in SHA256SUMS, which aludra-backup writes last, and every file named there is
# there, in the format this system reads (sealed.env). Sets RESTORE=1 then. Nothing announced:
# RESTORE=0. The contents are checked by backup_checked.
backup_listed() {
    RESTORE=0
    [ -e "$ANNOUNCED" ] || return 0
    [ -f "$BACKUP/SHA256SUMS" ]
    [ -f "$BACKUP/data.tar.000" ]
    grep -qx "format=$BACKUP_FORMAT" "$BACKUP/backup.txt"
    listed=$(sed 's/^[0-9a-f]\{64\}  //' "$BACKUP/SHA256SUMS" | sort)
    present=$(for file in "$BACKUP"/*; do
        [ "${file##*/}" = SHA256SUMS ] || echo "${file##*/}"
    done | sort)
    [ "$listed" = "$present" ]
    RESTORE=1
}

# backup_checked: the announced backup is unchanged (every checksum, every byte read) and fits
# the data area of this tablet. Runs before anything on the tablet is touched.
backup_checked() {
    backup_listed
    [ "$RESTORE" = 1 ] || return 0
    (cd "$BACKUP" && sha256sum --check --strict --quiet SHA256SUMS)
    bytes=$(sed -n 's/^bytes=//p' "$BACKUP/backup.txt")
    [ "$bytes" -le $((($(blockdev --getsize64 "$TARGET") - SEALED_FIXED_BYTES) * 9 / 10)) ]
}

# aludra_guard: a tablet that holds Aludra (FRINTERN of the old layout, data of this one) is
# erased only when its backup goes back onto it, or when the stick says so (aludra-no-backup.txt).
aludra_guard() {
    [ "$RESTORE" = 0 ] || return 0
    [ ! -e "$NO_BACKUP" ] || return 0
    for part in "$TARGET"p*; do
        [ -e "$part" ] || continue
        label=$(blkid -o value -s LABEL "$part" 2>/dev/null || true)
        case "$label" in
            FRINTERN | data)
                echo "The tablet holds Aludra ($part, $label), and the stick no backup of it"
                return 1
                ;;
        esac
    done
}

# restore_backup: the backup onto data (at /run/target-data), then read back from the internal
# storage and compared with the stick, file by file. The order of the stick keeps owners and modes.
restore_backup() {
    cat "$BACKUP"/data.tar.[0-9][0-9][0-9] | tar --extract --file=- --directory=/run/target-data
    [ ! -f "$BACKUP/device.tar" ] ||
        tar --extract --file="$BACKUP/device.tar" --directory=/run/target-data
    sync
    echo 3 > /proc/sys/vm/drop_caches
    cat "$BACKUP"/data.tar.[0-9][0-9][0-9] | tar --compare --file=- --directory=/run/target-data
    [ ! -f "$BACKUP/device.tar" ] ||
        tar --compare --file="$BACKUP/device.tar" --directory=/run/target-data
}

# grubenv <line>...: an environment block of GRUB with these lines, 1024 bytes filled with "#"
# (what grub-editenv writes, which the image does not have).
grubenv() {
    block="# GRUB Environment Block"
    for line; do block="$block
$line"; done
    printf '%s\n' "$block"
    head -c $((1024 - ${#block} - 1)) /dev/zero | tr '\0' '#'
}

# GRUB of the sealed system as on the stick, and grubenv with the root hash of the copied system:
# slot A good, slot B empty until the first update (build/grub.sh, RAUC's names). Without
# ALUDRA_STICK: the tablet never starts the installer (aludra-install.service.d).
boot_loader_sealed() {
    BITS=$(cat /sys/firmware/efi/fw_platform_size 2>/dev/null || echo 32)
    if [ "$BITS" = 64 ]; then MAIN=bootx64.efi; LOADER='\EFI\BOOT\BOOTX64.EFI'
    else MAIN=bootia32.efi; LOADER='\EFI\BOOT\BOOTIA32.EFI'; fi
    mkdir -p /run/target-esp
    mount "${TARGET}p1" /run/target-esp
    mkdir -p /run/target-esp/EFI/BOOT /run/target-esp/EFI/Microsoft/Boot
    cp "$SHARED/efi/bootia32.efi" /run/target-esp/EFI/BOOT/BOOTIA32.EFI
    cp "$SHARED/efi/bootx64.efi" /run/target-esp/EFI/BOOT/BOOTX64.EFI
    cp "$SHARED/efi/$MAIN" /run/target-esp/EFI/Microsoft/Boot/bootmgfw.efi
    grubenv "ORDER=A B" A_OK=1 A_TRY=0 B_OK=0 B_TRY=0 "A_ROOTHASH=$ROOTHASH" \
        > /run/target-esp/EFI/BOOT/grubenv
    read_back "$SHARED/efi/bootia32.efi" /run/target-esp/EFI/BOOT/BOOTIA32.EFI \
        "$SHARED/efi/bootx64.efi" /run/target-esp/EFI/BOOT/BOOTX64.EFI \
        "$SHARED/efi/$MAIN" /run/target-esp/EFI/Microsoft/Boot/bootmgfw.efi
    umount /run/target-esp
    sync
    forget_boot_entries
    efibootmgr -c -d "$TARGET" -p 1 -L Aludra -l "$LOADER" || true
    sync
}

# sealed_checks: before the countdown (aludra-install, check_target), quickly, and nothing written
sealed_checks() {
    sealed_source
    backup_listed
    aludra_guard
}

install_sealed() {
    sealed_source
    backup_checked
    aludra_guard
    partition_sealed
    copy_system_sealed
    data_sealed
    boot_loader_sealed
}
