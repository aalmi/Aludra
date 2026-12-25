# Getting started

Aludra turns an inexpensive x86 tablet into a photo frame. This page takes you to a running frame
in two ways: download the install image of a release, or build it from the source. Both end with a
USB stick that installs the tablet.

![The frame in landscape: a photo with place and date on the left, the time, the weather and the news on the right](images/home.webp)

Two things to know before you start:

- **Installing erases the tablet completely, Windows included.** Copy anything you want to keep
  first.
- **Wi-Fi: 2.4 GHz and WPA2 only.** The tested tablet's Wi-Fi does not support WPA3. Switch a
  WPA3-only router to "WPA2/WPA3" (transition mode). The frame says so when you choose such a
  network.

## What you need

- the tablet with its charger (see [Tested on](#tested-on))
- a USB stick, which is erased too: 16 GB or more for the download (the image holds the whole
  system and is about 9 GB), 8 GB or more for a stick that `write-stick.sh` writes
- a USB OTG adapter for the micro-USB port of the tablet
- for the download: a computer with [balenaEtcher](https://etcher.balena.io) (Mac, Windows or
  Linux)
- to build it yourself: a Mac to write the stick (`write-stick.sh` uses `diskutil`),
  [Docker](https://docs.docker.com/get-docker/) and git

## Download the image

Every [release](https://github.com/aalmi/Aludra/releases/latest) carries the install image
`aludra-install-<version>.img.xz`, its checksum in `SHA256SUMS` and the update bundle.

1. Download the image. To check it, compare the output of `shasum -a 256 <file>` (Mac, Linux) or
   `certutil -hashfile <file> SHA256` (Windows) with the line in `SHA256SUMS`.
2. Write the `.img.xz` to the stick with balenaEtcher, which unpacks it on the way.
3. Unplug the stick and plug it in again. It shows a drive called `ALUDRA`. The image installs
   nothing until you create an empty file `aludra-install.txt` there. Windows hides the ending of
   file names: if it already shows "Text Document" as the type, name the file only `aludra-install`.
4. Go on with [Install on the tablet](#install-on-the-tablet).

The drive has only 64 MB, so photos go on a micro-SD card. The image holds the sealed system. Its
installer erases a tablet that already holds Aludra only if the stick carries a backup of it or the
file `aludra-no-backup.txt` ([updates.md](updates.md)). To move such a tablet to a newer version,
[update it](updates.md) instead of installing it again.

## Or build the image yourself

![The six steps: build the image, write the USB stick, add your Wi-Fi (optional), plug the stick into the tablet, wait about 6 minutes, the frame is ready and you pair your phone](images/install.webp)

```sh
git clone https://github.com/aalmi/Aludra.git
cd Aludra
build/run.sh
```

`build/run.sh` builds the display, then the image in a pinned Debian container, and writes
`out/stick-head.img`. The first run takes about twenty minutes, later ones less. On a Mac with
Apple silicon Docker emulates the processor of the tablet, which is slower but works. Every Debian
package comes from one fixed day of [snapshot.debian.org](https://snapshot.debian.org)
([`build/pins.env`](../build/pins.env)), and `out/packages.txt` lists each one with its version
and source package.

Options, set as environment variables or files:

| Option | Effect |
|---|---|
| `PUBLIC=1` | an image to give away: no Wi-Fi, no SSH key and no password of yours, built from the last commit in an empty work folder. Needs a clean working copy. Also writes the sources of all Debian packages to `out/debian-sources.tar` (about 2 GB) |
| `ROOT_PW=…` | password for `root` on the console of the tablet. Your own builds only. Without it root has none |
| `build/authorized_keys` | a file with your SSH public key. Without it the SSH server stays off |
| `card-template/aludra-wifi.txt` | your Wi-Fi, built into your own image and copied to the stick. Never committed |

Two more variants:

```sh
build/run.sh test      # a whole disk image with photos for a virtual machine: out/aludra-test.img
build/run.sh sealed    # the sealed, read-only system with two slots for signed updates
```

The sealed build also writes `out/aludra-install.img` for a virtual machine, and
`build/vm-check.sh` installs and updates it there. How the sealed system works is described in
[updates.md](updates.md).

Your own builds keep the base system in the Docker volume `aludra-build` and build on it the next
time. A change to [`build/initial-settings.json`](../build/initial-settings.json) (the plugins a new
device starts with) reaches your own image only with a new base system, after `docker volume rm
aludra-build`. A `PUBLIC=1` build always starts from an empty volume.

## Write the stick

Plug the stick into the Mac and find its name:

```sh
diskutil list external
```

It appears as `/dev/disk4` or `/dev/disk5`, the number is different on every Mac. Replace `diskN` in the
commands below with the name of **your** stick, and check the size in the list first. Write the system and arm the stick for installation:

```sh
sudo ./write-stick.sh diskN install
```

The whole stick is overwritten. The script shows name and size of the disk and writes only after
you type its name again. It refuses internal disks and anything that is not a removable USB stick.
The stick then shows up as a drive called `ALUDRA`. A stick this script wrote before keeps the
photos on it. One it wrote before the drive was renamed keeps its name `FOTOS` as well. The frame
reads both names.

Without the word `install` the stick only starts the frame from the stick and leaves the tablet
as it is.

For the sealed system with signed updates ([updates.md](updates.md)), build it and add the word
`sealed`:

```sh
build/run.sh sealed
sudo ./write-stick.sh diskN sealed install
```

## Install on the tablet

1. **Add your Wi-Fi (optional).** Create a text file `aludra-wifi.txt` on the stick:

   ```text
   ssid=Name of your network
   password=Its password
   ```

   You can also set up Wi-Fi later on the tablet.
2. **Start the tablet from the stick.** Connect the stick with the OTG adapter. On a tablet that
   still runs Windows, open *Settings → Recovery → Advanced startup → Use a device*, or press the
   key for the boot menu on a USB keyboard while it switches on. Secure Boot has to be off in the
   UEFI setup.
3. **Wait.** A screen announces the installation for 30 seconds. Pulling out the stick or
   switching the tablet off in that time leaves Windows untouched. Then the tablet copies the
   system to its internal storage. A screen says when it is done and that the tablet switches
   off. Take out the stick. The installation took about six minutes on the Winpad X9, from switching on to the message that it is done.
4. **Switch the tablet on.** Aludra starts and asks once for the language, then for the country
   (it suggests one where it can) and whether place names may be shown. The country decides which widgets run
   where you live, how numbers and dates are written and which channels the Wi-Fi uses. You can
   change it later under General › Country and region. Put photos on a micro-SD card (any folder,
   JPEG, PNG, WebP, GIF or HEIC) and insert it.
5. **Pair your phone.** In the same Wi-Fi, open the address shown in the settings of the frame,
   for example `http://aludra.local/`. The first time, the page asks for a code that the frame
   then shows. Type it in, or scan the QR code in the settings of the frame. After that the phone
   stays paired and can upload photos and change settings.

   ![The settings of the frame show a QR code that pairs a phone](images/pairing.webp)

A tablet that still runs the software from before the project was called Aludra (it answers as
`fotorahmen.local`) is moved over in place and keeps its photos and settings. See
[updates.md](updates.md).

## Files on the card

Photos go on the card (a micro-SD card or the stick). Next to them the frame understands a few
files in the top folder. Each starts with `aludra-` so that it stands out among photos. The frame
mounts the card read-only, and nothing on it is ever executed. The one list of these names is
[`service/frame_service/card_files.py`](../service/frame_service/card_files.py).

| File | Written by | Read by | Effect |
|---|---|---|---|
| `aludra-wifi.txt` | you | the frame at start, the installer | a Wi-Fi network the frame does not know yet |
| `aludra-install.txt` | you or `write-stick.sh` | the installer | starting from this stick erases the tablet and installs the system |
| `aludra-diagnosis.txt` | you | the frame at start | a minute after every start the frame writes a report to the card |
| `aludra-no-backup.txt` | you | the installer of the sealed system | lets it erase a tablet that already holds Aludra without a backup |
| `aludra-installed.txt` | the installer | you | note that the tablet was installed from this stick |
| `aludra-install-log.txt` | the installer | you | log of the installation |
| `aludra-diagnosis-report.txt` | the frame | you | the report: device, drivers, Wi-Fi, services |
| `aludra-restore.txt` | the backup tool `aludra-backup` | the installer of the sealed system | the stick holds a backup that the installer checks and plays back |

The content of the trigger files does not matter, only the Wi-Fi file is read. In it, lines that
start with `#` are comments, an open network has no `password` line, and a network that hides its
name gets the line `hidden=yes`. The password is 8 to 63 bytes long and is stored on the card in
plain text. Set up Wi-Fi on the tablet instead if you do not want that.

After a successful installation the installer removes `aludra-install.txt`, so that another start
from the stick does not install again. If the screen says to check the stick instead, delete the
file on a computer before the stick goes back into a tablet.

The diagnosis report holds no password, but it does hold the addresses of the frame, the names of
its stored networks and the names of the networks in range. Read it before you attach it to a
public issue.

The names of the first version are still accepted: `wlan.txt` for the Wi-Fi file, `INSTALLIEREN.txt`
for the install trigger and `DIAGNOSE.txt` for the diagnosis trigger. If both names are stored on
the card, the new one wins. Settings do not belong on the card. They are set on the frame or on the
phone page.

## Tested on

| Device | Processor | Memory | Screen |
|---|---|---|---|
| Odys Winpad X9 | Intel Atom Z3735F (Bay Trail, 32-bit UEFI) | 2 GB | 800 × 1280 |

This is the only device anyone has run Aludra on. A device is described by one file in
[`service/devices/`](../service/devices/): screen, rotation, backlight, power button. The variable
`ALUDRA_DEVICE` names the description to use (the id, which is the file name without `.json`), and
without it the frame takes the Winpad X9. An image for another device sets the variable for every
service with a file in `rootfs/etc/systemd/system.conf.d/` that holds `[Manager]` and
`DefaultEnvironment=ALUDRA_DEVICE=<id>`.

Aludra needs an x86 tablet with an Intel processor (Bay Trail and similar) that can start from USB
over UEFI, whether it came with Windows or Android. Most ARM tablets (nearly all Android tablets,
iPads) do not work. That includes Samsung Galaxy tablets: their bootloader is locked and accepts
only firmware signed by Samsung, so neither the stick nor a flashing tool such as Odin can install
Aludra on them, and their processor is ARM. A tablet cannot be written from a computer over its
charging cable either, the stick is the way in. Another x86 tablet needs a device file of its own in `service/devices/`, and
nobody has tested one yet. If you try, expect to debug drivers, and
please [report what you find](../CONTRIBUTING.md).

## Other hardware

Aludra runs on x86 tablets only, because that is the one thing that has been tested. The program
itself does not care about the processor: the service is Python, the display is Qt Quick, and
neither contains code for one architecture. What ties the project to x86 is the system below it:

- **The image.** The build scripts and the pinned Debian snapshot are made for x86. An ARM image
  needs its own build for arm64.
- **The start.** The sealed system starts through GRUB over UEFI and switches slots with RAUC.
  Many ARM boards start differently (U-Boot, or the firmware of the Raspberry Pi), so the start
  chain and the slot switch would have to be redone.
- **Kernel and device tree.** Every ARM device needs a kernel with its drivers and a description of
  its hardware. On x86 one kernel fits almost all.
- **Graphics.** The display uses `eglfs_kms` on Mesa. On ARM that needs a free driver for the GPU
  (for example V3D on the Raspberry Pi, Panfrost on Mali, Freedreno on Adreno), and not every
  mobile GPU has one.
- **The device file.** Screen, rotation, backlight and power button of the new device in
  [`service/devices/`](../service/devices/). This is the smallest part.

The real obstacle is the device. Most ARM tablets (Samsung, Lenovo, Xiaomi and others) have a
locked bootloader and drivers that are not free, and no amount of work lets you install your own
system on them. A port is worth the effort only on open hardware. The most promising one is a
Raspberry Pi 4 or 5 with the official touch display. Nobody has started that. If you want to,
open an issue first so the work can be planned, and read
[CONTRIBUTING.md](../CONTRIBUTING.md).

## Run the service without a tablet

The service runs on any computer with Python 3.9 or newer. From the root of the repository:

```sh
mkdir -p /tmp/frame/etc /tmp/frame/card /tmp/frame/run
ALUDRA_TEST=/tmp/frame ALUDRA_PORT=8765 ALUDRA_FONTS=rootfs/usr/local/share/aludra/fonts \
  PYTHONPATH=service python3 -m frame_service
```

`ALUDRA_TEST` puts all data below one folder and switches system commands off. The phone page is
then at `http://127.0.0.1:8765/`. More in [`../service/README.md`](../service/README.md).
