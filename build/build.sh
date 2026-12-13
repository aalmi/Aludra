#!/bin/bash
# Builds the Aludra image. Runs in a Debian container (linux/amd64, --privileged).
#   /src  = project directory (read only)
#   /out  = output directory
#   /work = work directory, kept between runs (a volume): base system, start images
# Environment variables:
#   DISK_BYTES  size of the target drive in bytes (default 6 GiB for the test image)
#   MODE        test  -> complete image with a FAT32 photo partition (for QEMU)
#               stick -> only the head (GPT + ESP + system), for sticks of any size. write-stick.sh
#                        sets up the table and the photo partition on the Mac
#               sealed -> the sealed system with dm-verity and the image to install it from, with
#                        the partitions efi, system-a, system-b, data and ALUDRA (build/sealed.sh,
#                        docs/updates.md). KERNEL_EXTRA: more kernel arguments, for
#                        a test image only (build/vm-check.sh: the console on the serial port)
#   PUBLIC      0 (default) -> own build: the Wi-Fi of card-template/aludra-wifi.txt and
#                    build/authorized_keys go into the image if they exist. Root gets the
#                    console password ROOT_PW, without ROOT_PW none
#               1 -> image for publication: nothing personal, root account locked (access.sh).
#                    Starts from an empty work directory /work, so inherits nothing of earlier runs
#   INSTALL_TRIGGER  1 -> the test or install image carries aludra-install.txt on its photo partition
# The display is not built here: run display/tools/build.sh before (result in display/dist).
set -euo pipefail

DISK_BYTES=${DISK_BYTES:-$((6 * 1024 * 1024 * 1024))}
MODE=${MODE:-test}
case "$MODE" in test|stick|sealed) ;; *) echo "ERROR: MODE must be test, stick or sealed"; exit 1 ;; esac
PUBLIC=${PUBLIC:-0}
case "$PUBLIC" in 0|1) ;; *) echo "ERROR: PUBLIC must be 0 or 1"; exit 1 ;; esac
# A display that is not built should show at once, not after a quarter of an hour.
[ -f /src/display/dist/usr/local/lib/aludra/display/aludra-display ] ||
    { echo "ERROR: the display is not built: run display/tools/build.sh first"; exit 1; }
SUITE=trixie
ESP_MIB=128
# Fixed id of the system partition of the stick. It carries the same name (FRINTERN) as the
# installed system on purpose: the boot loader on the tablet finds the stick that way and starts it.
ROOT_UUID=f07a0a11-5c1c-4e6b-9a3d-0f0e0d0c0b0a
ROOT_MIB=3072
HEAD_MIB=$((1 + ESP_MIB + ROOT_MIB))
W=/work
R=$W/root
SHARED=$R/usr/local/share/aludra
# Packages of the base system. The base system is reused between runs (building it takes
# longest) and built anew as soon as this list changes: BASE is its fingerprint. So no package
# stays behind that was struck from the list here.
PACKAGES="linux-image-amd64 initramfs-tools zstd \
    firmware-realtek firmware-brcm80211 firmware-atheros firmware-misc-nonfree \
    mpv libgl1-mesa-dri libegl1 libgbm1 \
    wpasupplicant iw openssh-server systemd-timesyncd systemd-resolved efibootmgr fdisk python3 fonts-dejavu-core rfkill \
    ffmpeg util-linux-extra \
    exfatprogs dosfstools e2fsprogs parted rsync \
    libqt6quick6 libqt6quickshapes6 libqt6network6 qml6-module-qtquick qml6-module-qtquick-window qml6-module-qtquick-shapes qt6-qpa-plugins libinput10 \
    kbd console-setup keyboard-configuration locales tzdata less nano"
# Fixed inputs (build/pins.env): every package comes from one state of the Debian archive. The
# same state gives the same package versions. The sources of every package in the image lie there too.
# shellcheck source=pins.env
. /src/build/pins.env
SNAPSHOT=http://snapshot.debian.org/archive
# Time stamps in the image (version, files, file systems) come from SOURCE_DATE_EPOCH (build/run.sh:
# time of the last commit), not from the clock of the building machine.
SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$(date +%s)}
export SOURCE_DATE_EPOCH E2FSPROGS_FAKE_TIME=$SOURCE_DATE_EPOCH
# Raised when the image changes in a way that leaves files behind in a reused base system which
# rootfs.sh does not know of (users, directories, files made here). 2: renamed to Aludra.
LAYOUT=2
BASE=$(printf '%s' "$SUITE $DEBIAN_SNAPSHOT $PACKAGES $LAYOUT" | sha256sum | cut -c1-16)

# sources: sources.list for the build, every archive at the state DEBIAN_SNAPSHOT
sources() {
    printf 'deb [check-valid-until=no] %s/debian/%s %s main non-free-firmware\n' \
        "$SNAPSHOT" "$DEBIAN_SNAPSHOT" "$SUITE" "$SNAPSHOT" "$DEBIAN_SNAPSHOT" "$SUITE-updates"
    printf 'deb [check-valid-until=no] %s/debian-security/%s %s-security main non-free-firmware\n' \
        "$SNAPSHOT" "$DEBIAN_SNAPSHOT" "$SUITE"
}

export DEBIAN_FRONTEND=noninteractive
rm -f /etc/apt/sources.list.d/debian.sources
sources > /etc/apt/sources.list
apt-get update -qq
apt-get install -y -qq --no-install-recommends debootstrap ca-certificates \
    grub-efi-ia32-bin grub-efi-amd64-bin grub-common mtools dosfstools e2fsprogs fdisk cryptsetup-bin \
    imagemagick fonts-dejavu-core >/dev/null

mkdir -p $W
if [ "$PUBLIC" = 1 ]; then
    # An image for publication is made from scratch: no base system, no start image and no file
    # of an earlier own build (password hash, keys, Wi-Fi) may live on in it.
    echo "PUBLIC=1: emptying the work directory $W"
    find "$W" -xdev -mindepth 1 -delete
fi
if [ ! -f "$W/.rootfs-$BASE" ]; then
    # The start images come from the old base system as well and are made anew.
    rm -rf $R $W/.rootfs-* $W/.initrd-*
    debootstrap --arch=amd64 --variant=minbase \
        --components=main,non-free-firmware \
        --include=systemd,systemd-sysv,udev,kmod,dbus,iproute2,ca-certificates \
        $SUITE $R "$SNAPSHOT/debian/$DEBIAN_SNAPSHOT"

    sources > $R/etc/apt/sources.list
    # Needed before the packages are installed. rootfs.sh places them again below.
    install -D -m 644 /src/rootfs/etc/apt/apt.conf.d/99aludra $R/etc/apt/apt.conf.d/99aludra
    install -D -m 644 /src/rootfs/etc/initramfs-tools/conf.d/aludra $R/etc/initramfs-tools/conf.d/aludra

    mount -t proc proc $R/proc
    mount -t sysfs sys $R/sys
    mount --bind /dev $R/dev
    trap 'umount -lf $R/proc $R/sys $R/dev 2>/dev/null || true' EXIT
    printf '#!/bin/sh\nexit 101\n' > $R/usr/sbin/policy-rc.d; chmod +x $R/usr/sbin/policy-rc.d

    chroot $R apt-get update -qq
    # shellcheck disable=SC2086 # the list is a sequence of package names, each a word of its own
    chroot $R apt-get install -y -qq $PACKAGES
    chroot $R apt-get clean
    rm -rf $R/var/lib/apt/lists/*
    # Whoever installs packages on the device itself gets the current ones.
    cat > $R/etc/apt/sources.list <<EOF
deb http://deb.debian.org/debian $SUITE main non-free-firmware
deb http://deb.debian.org/debian $SUITE-updates main non-free-firmware
deb http://security.debian.org/debian-security $SUITE-security main non-free-firmware
EOF
    rm -f $R/usr/sbin/policy-rc.d
    umount -lf $R/proc $R/sys $R/dev
    trap - EXIT
    touch "$W/.rootfs-$BASE"
fi

# ---------- Configuration (placed anew on every run) ----------
bash /src/build/rootfs.sh /src $R
# The service (package frame_service), the bundled plugins and the page for phone and computer,
# without their tests, and the licence with its notice.
bash /src/build/program.sh /src $R
# The system is write-protected later: Python cannot compile anything then, so now. Without the
# time stamp of the source in the .pyc (unchecked-hash) they are the same in every build, and
# the start checks nothing.
chroot "$R" python3 -m compileall -q --invalidation-mode unchecked-hash \
    /usr/local/lib/aludra/service /usr/local/lib/aludra/plugins
# A user without rights for the data parts of the plugins (see service/README.md)
chroot "$R" id aludra-plugin >/dev/null 2>&1 ||
    chroot "$R" useradd --system --no-create-home --shell /usr/sbin/nologin aludra-plugin
# The user of the display (it does not run as root). No home directory: everything it writes
# lies in its RuntimeDirectory (aludra-display.service).
chroot "$R" id aludra >/dev/null 2>&1 ||
    chroot "$R" useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin \
        --groups video,input,render aludra
# ... and one for the image converter, which reads foreign pictures (service/frame_service/photos/ffmpeg.py)
chroot "$R" id aludra-convert >/dev/null 2>&1 ||
    chroot "$R" useradd --system --no-create-home --shell /usr/sbin/nologin aludra-convert
chmod 755 $R/usr/local/bin/*
chown -R 0:0 $R/usr/local
mkdir -p $R/srv/aludra/photos $R/srv/aludra/thumbs $R/srv/aludra/cache

echo aludra > $R/etc/hostname
printf '127.0.0.1 localhost\n127.0.1.1 aludra\n' > $R/etc/hosts
ln -sf /usr/share/zoneinfo/Europe/Berlin $R/etc/localtime
echo Europe/Berlin > $R/etc/timezone
sed -i 's/^# *de_DE.UTF-8 UTF-8/de_DE.UTF-8 UTF-8/' $R/etc/locale.gen
[ -e $R/usr/lib/locale/locale-archive ] || chroot $R locale-gen >/dev/null
echo 'LANG=de_DE.UTF-8' > $R/etc/default/locale
cat > $R/etc/default/keyboard <<EOF
XKBMODEL="pc105"
XKBLAYOUT="de"
XKBVARIANT=""
XKBOPTIONS=""
EOF

cat > $R/etc/fstab <<EOF
UUID=$ROOT_UUID  /  ext4  noatime,errors=remount-ro  0 1
tmpfs         /tmp    tmpfs nosuid,nodev,size=128m  0 0
EOF
# Settings and secrets lie on the data area (frame_service/data_area.py). /etc/aludra stays as
# an empty folder for etc-aludra.mount. A base system of an earlier build kept them there: they
# move as on a device, and where the data area has one already, the old one goes.
CONFIGURATION=$R/srv/aludra/configuration
mkdir -p $R/media/card $R/etc/aludra "$CONFIGURATION"
chmod 700 "$CONFIGURATION"
for old in "$R"/etc/aludra/* "$R"/etc/aludra/.[!.]*; do
    [ -f "$old" ] && [ ! -L "$old" ] || continue
    if [ -e "$CONFIGURATION/${old##*/}" ]; then rm -f "$old"; else mv "$old" "$CONFIGURATION/"; fi
done
# What a new device starts with: clock and weather switched on, as in the first version. Without
# this file no plugin would be on: the service knows none by name. Everything else are the
# defaults of the service. The rotation stands in the device description. A base system that has
# settings already keeps them: an own build reuses the base system of the volume aludra-build,
# so a change to initial-settings.json reaches it only with a new base system (README.md,
# "Build from source"). PUBLIC=1 always starts from an empty volume.
[ -e "$CONFIGURATION/settings.json" ] || install -m 600 /src/build/initial-settings.json "$CONFIGURATION/settings.json"
ln -sf ../run/systemd/resolve/stub-resolv.conf $R/etc/resolv.conf

rm -f $R/etc/ssh/ssh_host_*
# No machine ID in the image (machine-id(5)): every stick makes its own at its
# first start and keeps it, the installer gives every installed copy a new one. The file stays
# and is empty: a missing file or "uninitialized" would make the start a "first boot", in which
# systemd-firstboot asks at the console and the presets switch units on. Empty, it is the same
# in every build. D-Bus reads its own copy first. It is the file of systemd.
rm -f $R/etc/machine-id
: > $R/etc/machine-id
chmod 444 $R/etc/machine-id
mkdir -p $R/var/lib/dbus
ln -sfn /etc/machine-id $R/var/lib/dbus/machine-id
# Never a question at the console, even if a start counts as the first one after all.
chroot $R systemctl mask systemd-firstboot.service >/dev/null

# The SSH units are not in this list: access.sh switches them on only when a key lets somebody in.
for u in etc-aludra.mount srv-aludra.mount aludra-data.service aludra-install.service aludra-usb-network.service aludra-diagnosis.service aludra.service aludra-display.service aludra-card.service aludra-wifi.service aludra-clocks.service aludra-boot-logo.service aludra-shutdown-logo.service systemd-networkd.service systemd-resolved.service systemd-timesyncd.service; do
    chroot $R systemctl enable "$u" >/dev/null 2>&1 || { echo "ERROR: $u cannot be enabled"; exit 1; }
done
chroot $R systemctl disable systemd-networkd-wait-online.service >/dev/null 2>&1 || true
# Logging in: the console only with ROOT_PW (local only), SSH with a key only. Without a key the
# SSH server is off. access.sh places the credentials and the key of the builder, or removes
# them (PUBLIC=1).
PUBLIC=$PUBLIC bash /src/build/access.sh /src $R
# The built display into the image, see display.sh
bash /src/build/display.sh /src $R
# No QML module joins the image unnoticed: packages and qmldir folders as qml-modules.txt says.
bash /src/build/qml-modules.sh /src $R
chown -R 0:0 $R/usr/local/lib/aludra/display
chroot $R systemctl mask getty@tty1.service >/dev/null 2>&1 || true

# Pictures for the installation (the surface reports missing photos itself). Their texts are
# German: the user reads them on the screen.
mkdir -p "$SHARED"
# State of the system (build date): the service hands it on to the settings (Allgemein > Version)
date -u -d "@$SOURCE_DATE_EPOCH" +%Y-%m-%d > "$SHARED/version"
picture() { # picture <file> <colour> <line 1> <line 2> <line 3>
    convert -size 1920x1200 xc:black -font DejaVu-Sans -gravity center \
        -fill "$2" -pointsize 72 -annotate +0-110 "$3" \
        -fill '#cccccc' -pointsize 38 -annotate +0+10 "$4" \
        -fill '#cccccc' -pointsize 38 -annotate +0+80 "$5" \
        "$SHARED/$1"
}
picture install-countdown.png '#ff5555' 'Installing in 30 seconds' 'The internal storage will be erased completely.' 'To cancel, pull out the USB stick or switch off now.'
picture install-running.png '#ffcc33' 'Installing …' 'The system is being copied to the internal storage.' 'Do not switch off. This takes a few minutes.'
picture install-done.png '#66dd66' 'Installation complete' 'The tablet switches off in a moment.' 'Then pull out the USB stick, insert the SD card and switch on.'
picture install-armed.png '#ffcc33' 'Installed, but check the stick' 'aludra-install.txt could not be deleted from the stick.' 'Delete it on a computer, or the stick installs again at the next start.'
picture install-failed.png '#ff5555' 'Installation failed' 'The internal storage may already have been changed.' 'Details are in aludra-install-log.txt on the stick.'

KVER=$(find $R/lib/modules -mindepth 1 -maxdepth 1 -printf '%f\n' | sort -V | tail -n 1)
echo "Kernel: $KVER"
# The sealed system starts with an initrd made by dracut (build/initrd.sh), which needs packages
# the image does not have, and the system itself has RAUC (build/sealed-packages.sh). Those
# packages are listed with the others below.
if [ "$MODE" = sealed ]; then
    bash /src/build/initrd.sh /src "$R" "$W/initrd-sealed" "$KVER"
    bash /src/build/sealed-packages.sh /src "$R" "$W/sealed-packages"
fi

mkdir -p /out
# What the image holds, package by package, with the source package each one is built from: the
# sources of exactly these versions lie at the state DEBIAN_SNAPSHOT (offer of the sources of the
# parts under the GPL, THIRD-PARTY.md, "Source code"). GRUB is not installed in the image, but its code is
# in the start files made below with the GRUB of this container: those packages are listed too.
# Built-Using names sources built into a package (the kernel behind the signed kernel package).
# shellcheck disable=SC2016 # the format of dpkg-query, no variables of the shell
LISTED='${Package} ${Version} source ${source:Package} ${source:Version} built-using ${Built-Using}\n'
{
    echo "# Debian $SUITE, snapshot.debian.org $DEBIAN_SNAPSHOT"
    echo "# package version source source-package source-version built-using [name (= version), ...]"
    chroot $R dpkg-query -W -f "$LISTED"
    echo "# In the start files (EFI/BOOT/*.EFI, efi/*.efi), from the build container:"
    dpkg-query -W -f "$LISTED" grub-efi-ia32-bin grub-efi-amd64-bin grub-common
    if [ "$MODE" = sealed ]; then
        echo "# In the start image of the sealed system (boot/initrd.img), besides those of the image:"
        cat "$W/initrd-sealed/packages.txt"
        echo "# In the sealed system only (RAUC), besides those of the image:"
        cat "$W/sealed-packages/packages.txt"
    fi
} > /out/packages.txt
# An image to publish gets the sources of all these packages next to it.
rm -f /out/debian-sources.tar
[ "$PUBLIC" = 0 ] || bash /src/build/sources.sh /out/packages.txt $W/sources /out/debian-sources.tar
if [ "$MODE" = sealed ]; then
    bash /src/build/sealed.sh /src "$W" /out "$KVER"
    exit 0
fi

# ---------- Start images (the image with one system partition) ----------
# Two start images (initrd): the normal one for the installed system and a stick version that
# always mounts the stick partition as the system, whatever name the boot loader asks for.
HOOK=$R/etc/initramfs-tools/scripts/init-premount/aludra-stick
# (read, not $(cat <<...): the parenthesis of the case would end a command substitution in older bash)
IFS= read -r -d '' STICK_HOOK <<EOF2 || true
#!/bin/sh
# Starts from the USB stick as soon as its system partition is found.
case "\$1" in prereqs) echo ""; exit 0 ;; esac
U=/dev/disk/by-uuid/$ROOT_UUID
i=0
while [ \$i -lt 60 ] && [ ! -e \$U ]; do sleep 0.25; i=\$((i + 1)); done
[ -e \$U ] && echo "ROOT=UUID=$ROOT_UUID" >> /conf/param.conf
exit 0
EOF2
rm -f "$HOOK"
# Made anew whenever something they are made from changes: kernel, hook, the configuration of
# initramfs-tools and modprobe (rootfs/ places some) and the packages (firmware goes in as well).
INITRD=$({
    printf '%s\n%s' "$KVER" "$STICK_HOOK"
    find "$R/etc/initramfs-tools" "$R/etc/modprobe.d" -type f -print0 2>/dev/null | LC_ALL=C sort -z | xargs -0r sha256sum
    sha256sum "$R/var/lib/dpkg/status"
} | sha256sum | cut -c1-16)
if [ ! -f "$W/.initrd-$INITRD" ]; then
    rm -f "$W"/.initrd-*
    mount -t proc proc $R/proc; mount -t sysfs sys $R/sys; mount --bind /dev $R/dev
    chroot $R update-initramfs -u -k "$KVER" >/dev/null
    cp "$R/boot/initrd.img-$KVER" $W/initrd-normal
    mkdir -p "$(dirname "$HOOK")"
    printf '%s' "$STICK_HOOK" > "$HOOK"
    chmod 755 "$HOOK"
    chroot $R update-initramfs -u -k "$KVER" >/dev/null
    cp "$R/boot/initrd.img-$KVER" $W/initrd-stick
    umount -lf $R/proc $R/sys $R/dev
    touch "$W/.initrd-$INITRD"
fi
rm -f "$HOOK"
cp $W/initrd-stick "$R/boot/initrd.img-$KVER"
cp $W/initrd-normal "$SHARED/initrd-normal"
ln -sf "boot/vmlinuz-$KVER" $R/vmlinuz
ln -sf "boot/initrd.img-$KVER" $R/initrd.img
[ -s "$R/boot/initrd.img-$KVER" ] || { echo "ERROR: the initrd is missing"; exit 1; }

# ---------- Boot loader (32- and 64-bit UEFI) ----------
# In a file of its own, under the GPL-3.0-or-later like GRUB.
bash /src/build/grub.sh "$ROOT_UUID" "$W" "$SHARED/efi"

rm -f $W/esp.img
truncate -s ${ESP_MIB}M $W/esp.img
mkfs.vfat -F 32 -i 46524254 -n FRBOOT $W/esp.img >/dev/null
mmd -i $W/esp.img ::/EFI ::/EFI/BOOT
mcopy -i $W/esp.img $W/bootia32.efi ::/EFI/BOOT/BOOTIA32.EFI
mcopy -i $W/esp.img $W/bootx64.efi  ::/EFI/BOOT/BOOTX64.EFI

# ---------- System partition ----------
rm -f $W/root.img
truncate -s ${ROOT_MIB}M $W/root.img
# No file younger than SOURCE_DATE_EPOCH. mke2fs takes the time from E2FSPROGS_FAKE_TIME.
find $R -xdev -newermt "@$SOURCE_DATE_EPOCH" -print0 | xargs -0r touch -h -d "@$SOURCE_DATE_EPOCH"
mke2fs -q -t ext4 -L FRINTERN -U $ROOT_UUID -E hash_seed=$ROOT_UUID -O ^orphan_file,^metadata_csum_seed -d $R $W/root.img
echo "System partition holds: $(du -sh $R | cut -f1)"

# ---------- Partition table ----------
rm -f $W/disk.img
truncate -s "$DISK_BYTES" $W/disk.img
sfdisk -q $W/disk.img <<EOF
label: gpt
label-id: F07AB1E7-0000-4000-8000-000000000000
start=1MiB, size=${ESP_MIB}MiB, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name=FRBOOT, uuid=F07AB1E7-0001-4000-8000-000000000001
size=${ROOT_MIB}MiB, type=0FC63DAF-8483-4772-8E79-3D69D8477DE4, name=FRROOT, uuid=F07AB1E7-0002-4000-8000-000000000002
type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7, name=ALUDRA, uuid=F07AB1E7-0003-4000-8000-000000000003
EOF
dd if=$W/esp.img  of=$W/disk.img bs=1M seek=1 conv=notrunc status=none
dd if=$W/root.img of=$W/disk.img bs=1M seek=$((1 + ESP_MIB)) conv=notrunc status=none
sfdisk -l $W/disk.img

if [ "$MODE" = test ]; then
    # The photo partition as FAT32 with sample pictures
    P3_START=$(sfdisk -l -o Start $W/disk.img | tail -n 1 | tr -d ' ')
    P3_SECT=$(sfdisk -l -o Sectors $W/disk.img | tail -n 1 | tr -d ' ')
    truncate -s $((P3_SECT * 512)) $W/photos.img
    mkfs.vfat -F 32 -i 464f544f -n ALUDRA $W/photos.img >/dev/null
    for i in 1 2 3; do
        convert -size 1920x1200 "gradient:hsl($((i*90)),60%,35%)-black" -font DejaVu-Sans -gravity center \
            -fill white -pointsize 120 -annotate 0 "Testbild $i" $W/test$i.jpg
        mcopy -i $W/photos.img $W/test$i.jpg ::/
    done
    # Files for the card (card-template/README.md): the Wi-Fi file of an own build, the trigger on request.
    if [ "$PUBLIC" = 0 ] && [ -f /src/card-template/aludra-wifi.txt ]; then mcopy -i $W/photos.img /src/card-template/aludra-wifi.txt ::/; fi
    if [ "${INSTALL_TRIGGER:-0}" = 1 ]; then
        echo ja > $W/aludra-install.txt
        mcopy -i $W/photos.img $W/aludra-install.txt ::/
    fi
    dd if=$W/photos.img of=$W/disk.img bs=512 seek="$P3_START" conv=notrunc status=none
    rm -f $W/photos.img
    cp --sparse=always $W/disk.img /out/aludra-test.img
    echo "DONE: /out/aludra-test.img"
else
    # Only the head: write-stick.sh stretches the partition table to the size of the stick.
    dd if=$W/disk.img of=/out/stick-head.img bs=1M count=$HEAD_MIB status=none
    # The tail of the table that earlier builds wrote for one size of stick: nothing reads it any more.
    rm -f /out/stick-tail.bin /out/stick-tail.sector /out/stick-ende.bin /out/stick-ende.sektor
    echo "DONE: /out/stick-head.img (${HEAD_MIB} MiB), onto the stick with write-stick.sh"
fi
