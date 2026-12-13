#!/bin/bash
# SPDX-FileCopyrightText: 2026 The Aludra authors
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Makes the start files of the image with GRUB: the configuration each one carries inside, and one
# EFI program for 32- and one for 64-bit UEFI. These lines control how GRUB is put together, so
# they belong to its Corresponding Source (GPL-3.0, section 1) and go into the archive of sources
# beside an image (build/sources.sh). Like the rest of Aludra the file stands under the
# GPL-3.0-or-later (LICENSES/GPL-3.0-or-later.txt). build.sh runs it in the build
# container, with the GRUB of grub-efi-ia32-bin and grub-efi-amd64-bin.
#
# Usage: build/grub.sh <uuid> <work dir> <efi dir>
#   <work dir>/bootia32.efi, bootx64.efi          for the stick: start the partition with this uuid
#   <efi dir>/bootia32-intern.efi, bootx64-intern.efi  for the installed system: the partition
#                                                 labelled FRINTERN (the installer copies them)
#        build/grub.sh --sealed <efi dir> <boot dir> <hash offset>
#   the sealed system (docs/updates.md): <efi dir>/bootia32.efi, bootx64.efi for
#   the EFI partition of stick and tablet alike, <boot dir>/grub/aludra.cfg for the system itself
set -euo pipefail

# The sealed system: GRUB carries only how to find and choose a system (the embedded
# configuration), the system brings how it is started (its own aludra.cfg), so a change to that
# comes with an update. GRUB itself is never updated (docs/updates.md): what it hands to
# aludra.cfg is fixed for good, and a later aludra.cfg may use only that: disk, chosen (A or
# B), slot, roothash, data, efi, slot_a, slot_b (partition UUIDs) and ALUDRA_STICK.
# Partitions by their number on the drive GRUB was started from (fw_path: "(hd0,gpt1)/EFI/BOOT"):
# 1 efi, 2 system-a, 3 system-b, 4 data. Never by a name: with the stick put in, the tablet has
# every name twice. The root hash of each slot comes from grubenv on the EFI partition, outside
# the sealed system it vouches for.
# The choice follows RAUC's GRUB backend: the first slot of ORDER that is good (_OK=1) and still
# has a try gets it, noted before it starts (_TRY counts the starts). Marking it good after a
# healthy start (update/health.py) sets _TRY back to 0. A slot that is new from an update gets one
# try, one that was healthy before (_PROVEN=1, set by the health report) three: a single hang of a
# proven system changes nothing. A slot
# without a try left is passed over. When every good slot had its tries, the last good one of ORDER
# starts without a try:
# ORDER names the newest system first, so that is the one that ran before it. grubenv.old is the
# state before the last change (update/grubenv.py), for a grubenv a power cut broke in that moment.
# If anything is missing GRUB shows a line and restarts after 10 s: no shell of GRUB either.
sealed_config() {
    cat <<'EOF'
insmod part_gpt
insmod fat
insmod ext2
insmod regexp
insmod probe
insmod loadenv
insmod test
insmod all_video
set timeout=0
regexp --set=1:disk '^\(([^,)]+)' "$fw_path"
set env=($disk,gpt1)/EFI/BOOT/grubenv
load_env --file $env ORDER A_OK A_TRY A_PROVEN B_OK B_TRY B_PROVEN A_ROOTHASH B_ROOTHASH ALUDRA_STICK
if [ -z "$A_ROOTHASH" -a -z "$B_ROOTHASH" ]; then
    set env=($disk,gpt1)/EFI/BOOT/grubenv.old
    load_env --file $env ORDER A_OK A_TRY A_PROVEN B_OK B_TRY B_PROVEN A_ROOTHASH B_ROOTHASH ALUDRA_STICK
fi
EOF
    slot_choice
    cat <<'EOF'
probe --set=slot --part-uuid $root
probe --set=data --part-uuid ($disk,gpt4)
probe --set=efi --part-uuid ($disk,gpt1)
probe --set=slot_a --part-uuid ($disk,gpt2)
probe --set=slot_b --part-uuid ($disk,gpt3)
source /boot/grub/aludra.cfg
echo "Aludra: no system to start on $disk"
sleep 10
reboot
EOF
}

# slot_try <A|B>: inside the loop over ORDER, the try of one slot, if it has one left. The third
# start of a proven slot first, so that no slot gets two tries in one start.
slot_try() {
    cat <<EOF
    if [ -z "\$chosen" -a "\$name" = $1 -a "\$$1_OK" = 1 -a -n "\$$1_ROOTHASH" ]; then
        if [ "\$$1_PROVEN" = 1 -a "\$$1_TRY" = 2 ]; then set chosen=$1; set $1_TRY=3; fi
        if [ -z "\$chosen" -a "\$$1_PROVEN" = 1 -a "\$$1_TRY" = 1 ]; then set chosen=$1; set $1_TRY=2; fi
        if [ -z "\$chosen" -a "\$$1_TRY" != 1 -a "\$$1_TRY" != 2 -a "\$$1_TRY" != 3 ]; then
            set chosen=$1
            set $1_TRY=1
        fi
    fi
EOF
}

# The choice of the slot in the embedded configuration: chosen, root and roothash, the try noted.
slot_choice() {
    cat <<'EOF'
set chosen=
for name in $ORDER; do
EOF
    slot_try A
    slot_try B
    cat <<'EOF'
done
if [ -n "$chosen" ]; then
    save_env --file $env A_TRY B_TRY
else
    for name in $ORDER; do
        if [ "$name" = A -a "$A_OK" = 1 -a -n "$A_ROOTHASH" ]; then set chosen=A; fi
        if [ "$name" = B -a "$B_OK" = 1 -a -n "$B_ROOTHASH" ]; then set chosen=B; fi
    done
fi
if [ "$chosen" = B ]; then
    set root=($disk,gpt3)
    set roothash=$B_ROOTHASH
else
    set chosen=A
    set root=($disk,gpt2)
    set roothash=$A_ROOTHASH
fi
EOF
}

# slot_config <hash offset> [kernel arguments]: what the system brings, /boot/grub/aludra.cfg.
# The kernel finds the slot and the data area by the partition UUIDs GRUB read (stick and tablet
# carry the same names). systemd-veritysetup in the start image checks every block of the system
# against the root hash (restart-on-corruption: a changed block restarts the device). The root is
# checked by verity, so fsck is skipped (it would try to open it for writing). The data area is
# checked by the start image itself. No shell in the start image (rd.shell=0), a failure restarts
# (rd.emergency=reboot), as does a kernel panic after 10 s. RAUC learns from rauc.slot which slot
# runs, update/prepare the EFI partition and both slots from the UUIDs behind it.
slot_config() {
    cat <<EOF
if [ -n "\$roothash" -a -n "\$slot" -a -n "\$data" ]; then
    if [ "\$ALUDRA_STICK" = 1 ]; then set medium=aludra.stick; else set medium=; fi
    linux /boot/vmlinuz root=/dev/mapper/root ro rootfstype=ext4 roothash=\$roothash systemd.verity_root_data=PARTUUID=\$slot systemd.verity_root_hash=PARTUUID=\$slot systemd.verity_root_options=hash-offset=$1,restart-on-corruption aludra.data=PARTUUID=\$data rauc.slot=\$chosen aludra.efi=PARTUUID=\$efi aludra.slot-a=PARTUUID=\$slot_a aludra.slot-b=PARTUUID=\$slot_b \$medium fsck.mode=skip rd.shell=0 rd.emergency=reboot panic=10 quiet loglevel=3 consoleblank=0 vt.global_cursor_default=0${2:+ $2}
    initrd /boot/initrd.img
    boot
fi
EOF
}

if [ "${1:-}" = --sealed ]; then
    [ $# = 4 ] || { echo "usage: build/grub.sh --sealed <efi dir> <boot dir> <hash offset>" >&2; exit 1; }
    efi=$2 boot=$3
    mkdir -p "$efi" "$boot/grub"
    sealed_config > "$efi/grub-sealed.cfg"
    # KERNEL_EXTRA: more arguments for the kernel, for a test image only (a console on the serial port)
    slot_config "$4" "${KERNEL_EXTRA:-}" > "$boot/grub/aludra.cfg"
    grub-mkstandalone -O i386-efi   -o "$efi/bootia32.efi" "boot/grub/grub.cfg=$efi/grub-sealed.cfg"
    grub-mkstandalone -O x86_64-efi -o "$efi/bootx64.efi"  "boot/grub/grub.cfg=$efi/grub-sealed.cfg"
    rm "$efi/grub-sealed.cfg"
    exit 0
fi
[ $# = 3 ] || { echo "usage: build/grub.sh <uuid> <work dir> <efi dir>" >&2; exit 1; }
uuid=$1 work=$2 efi=$3

# config <search> <root>: the configuration. <search> sets the root of GRUB, the partition kernel
# and initrd are read from. <root> is what the kernel mounts as the system, with rw or ro.
config() {
    cat <<EOF
insmod part_gpt
insmod ext2
insmod all_video
$1
set timeout=0
linux /vmlinuz root=$2 rootwait fsck.mode=auto fsck.repair=yes quiet loglevel=3 consoleblank=0 vt.global_cursor_default=0
initrd /initrd.img
boot
EOF
}

config "search --no-floppy --fs-uuid --set=root $uuid" "UUID=$uuid rw" > "$work/grub.cfg"
grub-mkstandalone -O i386-efi   -o "$work/bootia32.efi" "boot/grub/grub.cfg=$work/grub.cfg"
grub-mkstandalone -O x86_64-efi -o "$work/bootx64.efi"  "boot/grub/grub.cfg=$work/grub.cfg"
# The installed system is found by its label, and so is a stick put in for rescue: it carries the
# same label. Kernel, initrd and system have to come from the one partition GRUB
# found, so the kernel is given its UUID rather than the label again, which the kernel might find
# on the other drive (an internal kernel on the system of the stick). The installed system is
# write-protected (fstab mounts its root read-only): the kernel mounts it read-only from the start
# as well, so it is not writable for the first part of the boot until systemd has read fstab. The
# stick stays writable.
# shellcheck disable=SC2016 # $root and $found are variables of GRUB, not of the shell
config 'search --no-floppy --label FRINTERN --set=root
probe --set=found --fs-uuid $root' 'UUID=$found ro' > "$work/grub-intern.cfg"
mkdir -p "$efi"
grub-mkstandalone -O i386-efi   -o "$efi/bootia32-intern.efi" "boot/grub/grub.cfg=$work/grub-intern.cfg"
grub-mkstandalone -O x86_64-efi -o "$efi/bootx64-intern.efi"  "boot/grub/grub.cfg=$work/grub-intern.cfg"
