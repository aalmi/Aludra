# Functions shared by the Aludra scripts (included with ". ").

# Only the service package knows how settings and credentials are stored. A script that needs one
# of them therefore reads no file itself but asks the package (frame_service/script_support.py):
#   ask_service rotation                       rotation of the picture: stored, else the device description's
#   ask_service wifi-names                     names of the known Wi-Fi networks (no password), one per line
#   ask_service store-wifi <folder> <target>   add the network of the Wi-Fi file in <folder> to the known ones below <target>
#   ask_service starts                         the boot record: per start the time, the battery and how the run before ended
ask_service() {
    PYTHONPATH=/usr/local/lib/aludra/service python3 -B -m frame_service.script_support "$@"
}

# system_disk: the name of the drive the running system lies on (sda, mmcblk0), empty if it
# cannot be told. The sealed system (docs/updates.md) runs on a mapping of dm-verity over its
# partition: there the parent of the root is the partition, and its parent the drive. lsblk names
# no parent of a mapping (seen in the VM): then it is the device
# below the mapping in sysfs (slaves).
system_disk() {
    source=$(findmnt -no SOURCE / 2>/dev/null || true)
    disk=$(lsblk -no PKNAME "$source" 2>/dev/null | head -n 1)
    if [ -z "$disk" ]; then
        mapping=$(readlink -f "$source" 2>/dev/null || true)
        for below in "/sys/class/block/${mapping##*/}/slaves/"*; do
            if [ -e "$below" ]; then disk=${below##*/}; break; fi
        done
    fi
    if [ -n "$disk" ] && [ -e "/sys/class/block/$disk/partition" ]; then
        disk=$(lsblk -no PKNAME "/dev/$disk" 2>/dev/null | head -n 1)
    fi
    echo "$disk"
}

# Rotation for pictures a script shows itself. If the package does not answer, nothing is turned.
picture_rotation() {
    rotation=$(ask_service rotation 2>/dev/null)
    case "$rotation" in 90|180|270) echo "$rotation" ;; *) echo 0 ;; esac
}

# How the photo card is mounted (aludra-mount-card), also when a script opens it for writing:
# no setuid programs, device files or executable files from outside, and no symbolic link is
# followed, so that a script of root that writes there cannot be led to another file.
CARD_OPTIONS=nosuid,nodev,noexec,nosymfollow

# open_card rw|ro: mount the photo card writable, or read-only again, with the options above.
open_card() {
    mount -o "remount,$1,$CARD_OPTIONS" /media/card
}

# copy_to_card <file> <name>: put a file into the top folder of the opened card, completely or
# not at all: written beside it first, then renamed in one step. "mv -T" replaces whatever has
# that name instead of writing into a folder of that name.
copy_to_card() {
    rm -f "/media/card/.$2.new" &&
        cp "$1" "/media/card/.$2.new" && sync &&
        mv -T "/media/card/.$2.new" "/media/card/$2" && sync
}
