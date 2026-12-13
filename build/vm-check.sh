#!/bin/bash
# Starts the sealed system in a VM with 32-bit UEFI, as the tablet has it, and looks at it
# (build/vm_check.py): the service answers, the display starts (and its first photo), the machine ID
# comes from the data area, how long the start takes with and without dm-verity, that a changed
# byte of the system is a read error, and updates with RAUC: good, broken, hanging and with power
# cuts (build/vm_update.py), and signed updates: what the system trusts and what it refuses
# (build/vm_signature.py), and on request the move of a tablet of the old layout to the sealed one
# with aludra-backup (build/vm_migration.py). Everything runs in a container (QEMU, OVMF for
# ia32, RAUC to make the bundles). Nothing is installed on this machine. Not part of ./check: an
# emulated x86 takes minutes to start, the updates take about an hour, the signed ones half an
# hour, the migration more than an hour. Run it after a change to the image build, to the start of
# the device or to its updates.
#
# Usage: VM_PASSWORD=<password> build/vm-check.sh [sealed|plain|corrupt|update|signature ...]
#        VM_PASSWORD=<password> build/vm-check.sh migration
#   needs out/aludra-install.img and out/aludra-system.img of
#     ROOT_PW=<password> KERNEL_EXTRA="console=ttyS0,115200 systemd.default_device_timeout_sec=600" \
#         build/run.sh sealed
#   (an own build: the console on the serial port and a password to log in there, and devices
#   may take ten minutes to appear: on a busy host the emulated start is that slow).
#   migration (not run without being named) needs out/aludra-stick-head.img of that build and
#   out/aludra-test.img of DISK_BYTES=4294967296 build/run.sh test (the old layout).
#   STICK_LABEL=FOTOS names the photo volume of its stick as on a stick written before the
#   rename, without it the volume is ALUDRA.
#   Results in out/vm/: vm-report.json, the console of each start, vm-display.png, vm-update.json,
#   vm-signature.json, the consoles migration-*-console.log. The bundles, their throwaway keys and
#   the disks of the updates and of the migration stay inside the container (about 6 and 9 GB),
#   gone with it.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/.." && pwd)
# shellcheck source=pins.env
. "$here/pins.env"
[ -n "${VM_PASSWORD:-}" ] || { echo "error: VM_PASSWORD (the ROOT_PW of the build) is needed" >&2; exit 1; }
for file in aludra-install.img aludra-system.img; do
    [ -f "$repo/out/$file" ] || { echo "error: out/$file is missing, see the head of this script" >&2; exit 1; }
done
case "${STICK_LABEL:-ALUDRA}" in
    ALUDRA | FOTOS) ;;
    *) echo "error: STICK_LABEL is ALUDRA or FOTOS" >&2; exit 1 ;;
esac
only=()
for name in "$@"; do
    case "$name" in
        sealed | plain | corrupt | update | signature) only+=(--only "$name") ;;
        migration)
            only+=(--only "$name")
            for file in aludra-stick-head.img aludra-test.img; do
                [ -f "$repo/out/$file" ] ||
                    { echo "error: out/$file is missing, see the head of this script" >&2; exit 1; }
            done
            ;;
        *) echo "usage: build/vm-check.sh [sealed|plain|corrupt|update|signature|migration ...]" >&2; exit 1 ;;
    esac
done
mkdir -p "$repo/out/vm"
# The packages come from the same state of the archive as the image. The container runs on the
# processor of this machine, QEMU emulates the x86 of the tablet.
exec docker run --rm --env VM_PASSWORD --env STICK_LABEL --env "DEBIAN_SNAPSHOT=$DEBIAN_SNAPSHOT" \
    --volume "$repo:/src:ro" --volume "$repo/out:/out" "$DEBIAN_IMAGE" bash -c '
set -euo pipefail
rm -f /etc/apt/sources.list.d/debian.sources
echo "deb [check-valid-until=no] http://snapshot.debian.org/archive/debian/$DEBIAN_SNAPSHOT trixie main" \
    > /etc/apt/sources.list
apt-get update -qq
apt-get install -y -qq --no-install-recommends qemu-system-x86 qemu-utils ovmf-ia32 grub-efi-ia32-bin \
    grub-common mtools e2fsprogs python3 rauc squashfs-tools cryptsetup-bin openssl \
    fdisk dosfstools openssh-client >/dev/null
cd /src
python3 -B -m build.vm_check --image /out/aludra-install.img --system /out/aludra-system.img --work /out/vm --scratch /scratch "$@"
' vm-check ${only[@]+"${only[@]}"}
