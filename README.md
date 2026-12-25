# Aludra photo frame

Aludra turns an inexpensive x86 tablet into a digital photo frame. Your photos with place and date,
the time, the weather and a few more things you choose. No cloud, no account, no subscription.

[Deutsch](README.de.md) · [Docs](docs/getting-started.md) ·
[Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

![Aludra in landscape: a photo with place and date on the left, the time, the weather and the news on the right](docs/images/home.webp)

<sub>Recording of the real display with example data. No real photo, place or person.</sub>

[![Download the latest release: install image, update bundle and checksums](branding/download-banner.svg)](https://github.com/aalmi/Aludra/releases/latest)

## Features

- A slideshow that shows where and when each photo was taken, read from the photo itself.
- Photos on the whole screen if you like, with a slow zoom and the time over them.
- Widgets beside the picture: clock, weather, sun and moon, earth, rain radar, night sky, news,
  waste collection, stocks, fuel prices, family calendar, countdown, a QR code for guests. Each one
  is a plugin.
- Widgets by country: the frame asks once for its country, lists the widgets that run there first
  and the others apart, and switches off what no longer fits when you change country. Nothing is
  deleted, and they come back with the country. The list has a search and filters, and every
  widget has a page with what it does and which sources it uses.
- News from a list of sources, in six languages, up to eight at a time, or from up to five feeds
  (RSS or Atom) you enter yourself. Only tagesschau and BBC News Arabic show their
  pictures. Every other source, and every feed of your own, appears as a text card without a
  photo. The phone page lists the shown news with a link to each article.
- A dock for the widgets: a tap on the screen shows a floating glass pill with one symbol for each
  widget that has a large view, and the settings at its end. Swiping up and down in a large view
  still changes the widget, and a settings symbol beside its close button opens the page of that
  widget.
- A short press on the power button and the night rest switch the screen off completely, backlight
  included.
- A page for your phone to upload photos and change settings. No server of ours, no account.
- A read-only system that writes data completely or not at all, made to survive a pulled plug.
- A sealed system with two slots (A/B): signed updates (RAUC) are written to the slot that is not
  running, and the tablet starts the previous system again if the new one does not come up.
  `aludra-backup` saves photos and settings to the stick before its installer replaces an older
  system. Tested in a virtual machine, and an update from a USB stick on the tablet itself
  ([docs/updates.md](docs/updates.md)).
- Your own build, with your own keys and updates, can run on a tablet too
  ([docs/own-software.md](docs/own-software.md)).

| | | |
|---|---|---|
| ![The large view of the weather](docs/images/weather.webp) | ![The large view of the news](docs/images/news.webp) | ![Sun and moon](docs/images/sky.webp) |

![The home view after a tap: the control bar over the photo and the dock below it, one symbol for each widget and the settings symbol at the end](docs/images/dock.webp)

## Languages

**Deutsch · English · Español · Italiano · Français · العربية**

One setting switches the language on the tablet, on the phone page and in every widget. Arabic
mirrors the whole layout. To add a language, see [docs/translations.md](docs/translations.md).

![The same view in Arabic, mirrored](docs/images/home-arabic.webp)

## Phone page

In your home network the frame serves a page for phone and computer. A phone is paired once with
a code or a QR code shown on the frame.

| | | |
|---|---|---|
| ![The phone page: the photos of the frame](docs/images/phone-photos.webp) | ![The phone page: the widgets and their order](docs/images/phone-widgets.webp) | ![The settings of the frame with the QR code for pairing](docs/images/pairing.webp) |

## Tested on

Aludra runs every day on one tablet. Nothing else has been tested.

| Device | Processor | Memory | Screen |
|---|---|---|---|
| Odys Winpad X9 | Intel Atom Z3735F (Bay Trail, 32-bit UEFI) | 2 GB | 800 × 1280 |

Aludra needs a tablet with an Intel processor (Bay Trail and similar) that starts from USB over
UEFI, whether it came with Windows or Android. Most ARM tablets (nearly all Android tablets, iPads)
do not work. That includes Samsung Galaxy tablets: their bootloader is locked and accepts only
firmware signed by Samsung, so neither the stick nor a flashing tool such as Odin can install
Aludra on them, and their processor is ARM. Why only x86 and what a port to other hardware would
take: [docs/getting-started.md](docs/getting-started.md#other-hardware). Another x86 tablet needs a device file of its own in `service/devices/`:
[docs/getting-started.md](docs/getting-started.md#tested-on).

## Install

The newest version is always on the
[latest release](https://github.com/aalmi/Aludra/releases/latest) page. You need no build tools.

**What you need:** the tablet with its charger, a USB stick of 16 GB or more, a USB OTG adapter for
the tablet, and a Mac, Windows or Linux computer with [balenaEtcher](https://etcher.balena.io).

**Installing erases the stick and the whole tablet, Windows included.** Does the tablet already run
Aludra? Then [update](#update) it instead. The installer refuses to erase it.

1. **Download** `aludra-install-<version>.img.xz` from the
   [latest release](https://github.com/aalmi/Aludra/releases/latest). You do not have to unpack it.
2. **Write the stick.** Open balenaEtcher, choose the file, choose the stick, click *Flash*.
3. **Allow the installation.** Unplug the stick and plug it in again. A small drive called `ALUDRA`
   appears. Create an empty text file named `aludra-install.txt` on it. Without this file the stick
   installs nothing. If Windows already shows the type "Text Document", name it only
   `aludra-install`.
4. **Start the tablet from the stick.** On a tablet with Windows: *Settings → Recovery → Advanced
   startup → Use a device*. Secure Boot has to be off
   ([more about this step](docs/getting-started.md#install-on-the-tablet)).
5. **Wait about 6 minutes.** When the screen says that it is done, the tablet switches off. Take out
   the stick and switch the tablet on. Aludra asks for language and country. Then set up the Wi-Fi
   in the settings and pair your phone.

Put your photos on a micro-SD card or upload them with your phone. The installer has run on the
Winpad X9 from a stick we built ourselves. The way with the downloaded image and balenaEtcher has
not been tried on a tablet yet, so please [tell us](https://github.com/aalmi/Aludra/issues) how it
went. More details: [docs/getting-started.md](docs/getting-started.md).

## Update

Photos and settings stay.

**Over Wi-Fi.** Aludra looks for a new version once a day and installs it at night while the charger
is plugged in. To look right away, open *Settings › General › Software update* and tap *Check now*.

**With a USB stick or SD card:**

1. Download `aludra-<version>.raucb` from the
   [latest release](https://github.com/aalmi/Aludra/releases/latest).
2. Copy it onto an SD card or a USB stick (FAT32 or exFAT), not into a folder. The stick you
   installed from is too small for it.
3. Put it into the tablet. The tablet reads only one drive, so take out any other card first.
4. Open *Settings › General › Software update* and tap *Install from SD card*. The button has this
   name for a stick too.
5. When the update is loaded, take out the stick, connect the charger, tap *Now* and then *Install*.
   The battery needs at least 50 %.

**A system you built yourself** finds nothing over Wi-Fi if it was built without an update address.
Update it once with the release file as above, after that Wi-Fi works too. A system built without the
word `sealed` takes no updates and has to be installed again. More:
[docs/updates.md](docs/updates.md).

## Build it yourself

For your own changes and your own keys. You need Docker, git and a Mac to write the stick.

```sh
git clone https://github.com/aalmi/Aludra.git
cd Aludra
build/run.sh sealed
diskutil list external
sudo ./write-stick.sh diskN sealed install
```

`diskN` is the name of your USB stick in the list (for example `disk4`, different on every Mac).
Check the size before you type it. All options: [docs/getting-started.md](docs/getting-started.md)
and [docs/own-software.md](docs/own-software.md).

![The six steps: build the image, write the USB stick, add your Wi-Fi (optional), plug the stick into the tablet, wait about 6 minutes, the frame is ready and you pair your phone](docs/images/install.webp)

## Documentation

| Page | What |
|---|---|
| [docs/getting-started.md](docs/getting-started.md) | download or build, write the stick, install, tested devices |
| [docs/architecture.md](docs/architecture.md) | service, display, phone page, the API |
| [docs/plugins.md](docs/plugins.md) | write a plugin |
| [docs/translations.md](docs/translations.md) | languages and how to add one |
| [docs/testing.md](docs/testing.md) | `./check` and the checks outside it |
| [docs/updates.md](docs/updates.md) | the sealed system, updates, moving an older device |
| [docs/own-software.md](docs/own-software.md) | your own build, keys and updates on a tablet that runs a release |
| [docs/data-sources.md](docs/data-sources.md) | which sources are asked, on which terms |
| [docs/renaming.md](docs/renaming.md) | give the project or a fork another name |
| [service/](service/README.md), [display/](display/README.md), [remote/](remote/README.md), [tests/](tests/README.md) | the READMEs of the parts |

## Privacy

The frame talks to the internet only for what you switch on, plus the clock (NTP) and a place you
search for. Place names of photos are looked up with a rounded position, and only if you allow it.
The news sources allow private, non-commercial use in your own household only: no frame with news
in a shop, a surgery, an office or another public place. A news feed of your own is fetched by the
frame itself, so its site sees the address of your internet connection. Sources and terms:
[docs/data-sources.md](docs/data-sources.md).

## How it is made

Most of the code was written with an AI coding assistant (Claude Code) under the direction of the
project owner. The owner reviewed parts of the code by spot checks and tries the system on a real
tablet, but did not read every line. The development history before the first release is not
published, this repository starts with one commit. All code goes through the same automated tests,
whoever wrote it, and the tests are part of what the repository offers for review.

## Licence

Aludra is free software under the GNU General Public License, version 3 or later
([LICENSE](LICENSE), [NOTICE](NOTICE)). The name and the logo are not part of that licence
([TRADEMARKS.md](TRADEMARKS.md)). The fonts stay under the SIL Open Font License, and the maps of
earth and moon are NASA works. Details in [THIRD-PARTY.md](THIRD-PARTY.md).

An image also holds Debian with many programs under their own licences, and vendor firmware that
is not free software. Every release carries, next to the image, `packages.txt` with every Debian
package and its version, and `debian-sources.tar` with the source package of each one, taken from
the same snapshot of snapshot.debian.org ([THIRD-PARTY.md](THIRD-PARTY.md#source-code)).

The display links Qt 6 dynamically, which is under the GNU Lesser General Public License,
version 3 ([LGPL-3.0](https://www.gnu.org/licenses/lgpl-3.0.html), which builds on the
[GPL-3.0](https://www.gnu.org/licenses/gpl-3.0.html)). Its source is in `debian-sources.tar`, and
the image carries both texts under `/usr/share/common-licenses/` and the licence of every package
under `/usr/share/doc/<package>/copyright`. The image of a release locks root. How to put a
version of your own on your tablet is in [docs/own-software.md](docs/own-software.md).
