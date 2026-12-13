# Third-party parts

Aludra's own code is under the GNU General Public License, version 3 or later (`LICENSE`, SPDX
`GPL-3.0-or-later`). Every copy carries the notice in `NOTICE`. The parts listed here come from
others and keep their own licences, in the repository and in every image. Author and licence of
every file are in `REUSE.toml`, the licence texts in `LICENSES/`. `./check licences` fails when a
file has no statement. This page is an inventory, not legal advice.

The name and the logo "Aludra" are not licensed with the code. A changed version that someone
redistributes gets a name and a logo of its own (`TRADEMARKS.md`).

## Licence notice

The short version for anyone who redistributes the project:

- The source code is under the GPL-3.0-or-later. Whoever redistributes passes on the licence text,
  the notice from `NOTICE` and the complete source code under the same licence.
- The shipped fonts are not under the licence of Aludra: `Inter.ttf`, `NotoSansArabic-Regular.ttf`
  and `NotoSansArabic-Bold.ttf` in `rootfs/usr/local/share/aludra/fonts/` are under the SIL Open
  Font License 1.1 and stay under it, in every copy and after a change too. Their licence texts lie
  next to them and go with every copy.
- The moon map and the two earth maps are NASA works. NASA asks to be named as the source. Its
  logo and anything that looks like an endorsement are off limits.
- Some constants of the calculation of sun and moon come from SunCalc (BSD 2-Clause License). Its
  licence text with the copyright notice, `LICENSES/BSD-2-Clause.txt`, goes with every copy.
- An image built from the project also holds Debian with many programs under their own licences,
  and vendor firmware that is not free software. Whoever redistributes an image takes on the duties
  of those licences, see [The image](#the-image).
- The tablet shows the same under Settings → General → "Licences and sources".

## In the repository

| Part | Where | Licence | Licence text |
|---|---|---|---|
| Font Inter 4.001 | `rootfs/usr/local/share/aludra/fonts/Inter.ttf` | SIL Open Font License 1.1 | `Inter-LICENSE.txt` beside it |
| Font Noto Sans Arabic 2.005 (Regular, Bold) | `rootfs/usr/local/share/aludra/fonts/NotoSansArabic-*.ttf` | SIL Open Font License 1.1 | `NotoSansArabic-LICENSE.txt` beside it |
| Inter and Noto Sans Arabic, reduced for the website | `website/assets/font/` | SIL Open Font License 1.1 | `Inter-LICENSE.txt`, `NotoSansArabic-LICENSE.txt` beside them |
| Moon map (NASA SVS, CGI Moon Kit) | `plugins/sky/assets/moon-map.jpg` | NASA media rules | `LICENSES/LicenseRef-NASA-Media.txt`, origin in `plugins/sky/assets/SOURCE.txt` |
| Earth maps (NASA Blue Marble, NASA Earth Observatory Black Marble 2016) | `plugins/earth/assets/earth-day.jpg`, `earth-night.jpg` | NASA media rules | `LICENSES/LicenseRef-NASA-Media.txt`, origin in `plugins/earth/assets/SOURCE.txt` |
| Names of countries and languages (Unicode CLDR 48) | `service/frame_service/countries.json`, `language_names.json` | Unicode License v3 | `LICENSES/Unicode-3.0.txt` |
| Constants of the calculation of sun and moon (SunCalc 1.9.0) | `service/frame_service/kit/frame_kit/astro.py` | BSD 2-Clause License, together with the GPL of the project | `LICENSES/BSD-2-Clause.txt` |
| Contributor Covenant 2.1 | `CODE_OF_CONDUCT.md` | CC BY 4.0 | `LICENSES/CC-BY-4.0.txt` |
| Recorded answers of data sources (test data) | `plugins/*/tests/data/`, listed in `REUSE.toml` | CC BY 4.0 (Open-Meteo, Tankerkönig, Deutscher Wetterdienst via Bright Sky), public domain (NOAA NWS) | `LICENSES/` |

Everything else in the repository is the project's own work, the icons included, and so is the rest of
the calculation of sun and moon. The other test
data are made up. What the data sources Aludra asks at runtime allow is in
[docs/data-sources.md](docs/data-sources.md).

### Fonts

- Inter: <https://github.com/rsms/inter>, "Copyright (c) 2016 The Inter Project Authors", without a
  reserved font name. `Inter-LICENSE.txt` is the `copyright` file of the Debian package
  `fonts-inter` and holds the full OFL text.
- Noto Sans Arabic: <https://github.com/notofonts/arabic>, "Copyright 2015-2020 Google LLC".
  `NotoSansArabic-LICENSE.txt` is the `copyright` file of the Debian package `fonts-noto-core`
  with the OFL text.
- The OFL lets the fonts be bundled with any software as long as every copy carries the copyright
  notice and the licence. The fonts must not be sold on their own, and a changed font stays under
  the OFL. The display loads them at runtime as separate files (`display/src/fonts.cpp`).

### Names of countries and languages

- The names of all countries of ISO 3166 and all languages of ISO 639-1 in the languages of the
  frame come from the Unicode Common Locale Data Repository (CLDR), version 48, as Node.js 24
  carries it (ICU 78.3). `build/cldr-names.mjs` writes them with `Intl.DisplayNames`. The codes
  of the countries come from `iso3166.tab` of the time zone database, which is in the public
  domain.
- The Unicode License v3 lets the data be copied, changed and passed on, as long as the copyright
  and permission notice goes with them (`LICENSES/Unicode-3.0.txt`). The image carries it in
  `/usr/local/share/doc/aludra/Unicode-3.0.txt`, and "Licences and sources" on both surfaces names
  the data.
- Disputed names follow CLDR, so that Aludra decides no question of borders or names itself.
  A name that is to differ goes into `OVERRIDES` in the script, then the files are
  written again.

### Sun and moon

- The constants of the rise and set of the sun (`sun_times`) and of the mean orbit of the moon (in
  `moon_phase_deg`) in `service/frame_service/kit/frame_kit/astro.py` are those of SunCalc 1.9.0,
  <https://github.com/mourner/suncalc>, "Copyright (c) 2014, Vladimir Agafonkin", under the BSD
  2-Clause License. The author writes his first name "Volodymyr" in the current version of the
  licence file (2026), and it is the same person. The Python code is written in a form of its own, but it is named here as the
  source of those values.
- The BSD 2-Clause License asks that every copy keeps the copyright notice, the conditions and the
  disclaimer. `LICENSES/BSD-2-Clause.txt` is the licence file of SunCalc at tag `v1.9.0`, unchanged.
  The image carries it in `/usr/local/share/doc/aludra/BSD-2-Clause.txt`, and "Licences and sources"
  on both surfaces names SunCalc.
- The position of the sun follows the approximate solar coordinates of the US Naval Observatory,
  a work of a US agency.

### NASA maps

- The moon map is reduced from `lroc_color_poles_2k.tif` of the CGI Moon Kit,
  <https://svs.gsfc.nasa.gov/4720>. The page asks: "Please give credit for this item to: NASA's
  Scientific Visualization Studio". The large view "Sun and moon" shows that credit.
- The rules of NASA for images and media are at
  <https://www.nasa.gov/nasa-brand-center/images-and-media/>. NASA content is generally not subject
  to copyright in the United States, NASA should be named as the source, and its insignia and logo
  are protected. A use must not suggest that NASA endorses a product.
- Where each map comes from and how it was changed is in the `SOURCE.txt` beside it.

## The image

An image built with `build/run.sh` holds a Debian base system (trixie) with the Linux kernel,
systemd, wpa_supplicant, OpenSSH, Mesa, Qt, Python, ffmpeg, mpv and more, plus boot files made by
GRUB. None of it is in the repository. These are separate programs: Aludra links Qt and calls
ffmpeg and mpv as processes. Each keeps its own licence. The image is an aggregate in the sense of
GPL-3.0 section 5.

| Part | Licence | How Aludra uses it |
|---|---|---|
| Qt 6.8 (Debian packages) | LGPL-3.0 (or GPL-2.0/3.0) | linked dynamically by the display |
| GRUB | GPL-3.0-or-later | boot files made by `build/grub.sh` |
| ffmpeg | GPL-2.0-or-later (Debian build) | called as a process to make photos smaller |
| mpv | GPL-2.0-or-later | shows the screens of the installer |
| Python 3 | Python Software Foundation License 2 | runs the service and the plugins |
| Font DejaVu (`fonts-dejavu-core`) | Bitstream Vera style | the screens of the installer |
| Firmware from `non-free-firmware` | vendor terms, redistributable, not free | Wi-Fi and Bluetooth of the tablet and of similar tablets |
| other Debian packages | per package, mostly GPL, LGPL, BSD, MIT | the base system |

The licence of every package is in the image under `/usr/share/doc/<package>/copyright` and
`/usr/share/common-licenses/`. The build keeps these folders.

### Source code

Whoever offers an image for download conveys the GPL programs in it and has to offer their source
code. A build with `PUBLIC=1` puts it next to the image:

- `out/packages.txt` names every Debian package with its version and source package. All packages
  come from one fixed day of snapshot.debian.org (`build/pins.env`).
- `build/sources.sh` fetches the source package of each one, the GRUB sources and those named in
  `Built-Using`, and writes `out/debian-sources.tar` (about 2 GB) with `build/grub.sh` and the GPL
  text.
- The source code of Aludra itself is the Git tag of the release.

Every release of the project is built that way, and `build/release_github.sh` puts
`packages.txt`, `debian-sources.tar` and `pins.env` next to the image and the update bundle, from
the same build. The notes of each release say so. A release stops before anything is published
when one of the files is missing or when a file reaches the 2 GiB GitHub allows. Unpack a source
package with `dpkg-source -x debian-sources/<name>_<version>.dsc`.

Qt is linked dynamically, so a changed Qt with the same interface can replace the Debian
libraries. Its licence, the LGPL-3.0, is the GPL-3.0 with additional permissions. Both texts are at
<https://www.gnu.org/licenses/lgpl-3.0.html> and <https://www.gnu.org/licenses/gpl-3.0.html>, and
in every image under `/usr/share/common-licenses/LGPL-3` and `GPL-3` (package `base-files`). The
source of the Qt version of a release is in its `debian-sources.tar` (`qt6-base`,
`qt6-declarative`). How to build, sign and install your own system, also on a tablet that runs
the locked image of a release, is in [docs/own-software.md](docs/own-software.md).
