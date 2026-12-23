# Architecture

Aludra turns a tablet into a photo frame. This page says how the code is laid out, where data lives,
which routes the service answers and how plugins run. Names in code and in the API are English.

## Three parts

| Part | What it does | May | May not |
|---|---|---|---|
| **Service** (Python, standard library only) | fetches data, drives the system, stores settings, offers the API | network, files, system commands | know anything about how things look |
| **Display** (Qt Quick, on the tablet) | shows the state, hands input to the service | call the API of the service | write files, start system commands, fetch from the internet |
| **Phone page** (web, on a phone or computer) | settings and photo upload | call the API of the service | hold logic the service does not know |

One thing follows from the hardware: only the display is the DRM master and so only it can switch
the panel off (DPMS). It does that itself while the screen rests, and the service goes on writing
the backlight for devices whose driver heeds it.

There is one source of truth. The state lives in the service. The display and the phone page hold a
copy and never work out again what the service has already delivered.

The API is a contract between the parts. Fields are added, not given a new meaning. Whoever removes
or changes a field raises the API version and adapts both surfaces in the same commit.

Dependencies point inwards. Widgets know the state and the style values but not each other. Plugins
do not know each other either.

Each part has a README with the details: [service](../service/README.md),
[display](../display/README.md), [phone page](../remote/README.md) and [tests](../tests/README.md).

## Directory map

```
service/            the service: Python package frame_service, device descriptions in devices/, tests/
display/            the display on the device: qml/ (Qt Quick), src/ (the C++ part: start, event stream,
                    guards), tests/
remote/             the phone page: page/ (what the service hands out), tests/, tools/
plugins/<id>/       bundled plugins: plugin.json, source.py, Card.qml, Detail.qml, texts/, tests/
                    (plugins/example is the template for authors and does not go onto the device)
rootfs/             system files of the device (systemd units, udev rules, scripts, fonts)
build/              image build: run.sh (call on your machine), build.sh (in the container),
                    sealed.sh and sealed/ (the sealed system), pins.env (pinned inputs), vm-check.sh
migration/          moves a device installed before the rename to Aludra
card-template/      template of the files for the photo card
branding/           logo and icons
website/            the project website (built and checked, not published)
tests/              tests of the device scripts (system/), of the image build (build/), shared helpers
                    (lib/) and checks that only read files (static/)
docs/               these pages
check               runs every check of the repository
check-plugin        checks and shows one plugin without a tablet
write-stick.sh      writes the built system to a USB stick (macOS)
```

On the device the program is installed under `/usr/local/lib/aludra/` (`service/`, `display/`,
`plugins/`, `remote/page/`).

## Where data lives

Everything that changes at runtime and has to survive a restart is stored on the data area
`/srv/aludra`. The system itself can therefore be read-only and replaced as a whole. What only
counts until the next restart is kept in memory (`/run`, `/tmp`, `/var`).

| Place | Content |
|---|---|
| `/srv/aludra/configuration/settings.json` | what the user chose: core settings under the names of the API, plugins with their settings, their order |
| `/srv/aludra/configuration/secrets.json` | the known Wi-Fi networks with passwords and the hidden settings of plugins (`secret`, lists with a secret address). No password and no secret address in it is sent to a surface |
| `/srv/aludra/photos/`, `thumbs/`, `meta/`, `cache/`, `incoming/` | uploaded photos, their thumbnails, capture data and captions, shrunk copies, uploads in progress |
| `/srv/aludra/paired-devices.json` | the paired phones and computers with the hash of their token, never the token |
| `/srv/aludra/plugins/` | plugins the user added |
| `/srv/aludra/plugin-kept/<id>.json` | the little a data part keeps across restarts (`keep`, up to 64 kB) |
| `/srv/aludra/update/` | the state of software updates on the sealed system: channel and mode, the waiting version, the last look and result, the choice of the owner. The developer options `own-source` and `own-keys/` ([updates.md](updates.md)) |
| `/srv/aludra/starts.jsonl`, `end.json`, `start-duration.json`, `clock` | boot record, start durations and the clock stamp |
| `/run/aludra/plugin-files/<id>/` | files a data part stored, such as news pictures. In memory |
| `/run/aludra/display-token` | the token of the display, created at the first start after power-on |
| `/media/card` | the photo card or stick, mounted read-only |

Both JSON files are readable for root only and are written through a new file that is renamed over
the old one. Shell scripts read none of these files, they ask the service package. The data of a
plugin is held in memory only and fetched again after a restart.

A photo is called `internal:<file name>` or `card:<path below the card>` wherever something outlasts
the moment. Its `id` and the names of its shrunk copies come from that name, so both stay valid when
the data directory or the mount point of the card moves.

The full list of files with modes is in the [service README](../service/README.md). The files on the
card that mean something to the frame are listed in [getting-started.md](getting-started.md).

## API

There is one API, version 2, and every path of it starts with `/api/v2/`. It speaks HTTP/1.1 without
TLS on port 80 with `GET` and `POST` only. Bodies are JSON in UTF-8 with English names in
`snake_case`, times are Unix seconds (UTC), and a missing value is `null` and never left out. An
error has a fitting status and `{"error": {"code": ..., "message": ...}}`, and the surface picks the
sentence for the user by `code`. The service only answers under one of its own names or an IP
address, and an `Origin` has to match the `Host`. The service sends no finished display texts, the
surface formats dates and numbers.

Three kinds of callers exist. The display on the device sends a token from a file only it can read
and may use everything. A phone or computer that paired once, with the code on the screen or the QR
code, carries a cookie and may use everything except the routes marked "display only". Everyone else
gets the phone page and the three public pairing routes, and `401` with `not_paired` for the rest.

`service/tests/test_route_overview.py` keeps this table complete. The fields of each route are in
the code under `service/frame_service/api_v2/`.

| Route | Purpose |
|---|---|
| `GET /api/v2/state` | the whole state for a surface. With `?since=<revision>` the answer is `304` as long as nothing changed. From the display it is also its sign of life |
| `GET /api/v2/events` | event stream (SSE): `state` with the new `revision`, `shutdown` on a long press of the power button |
| `GET /api/v2/pairing` | public: whether this browser is paired |
| `POST /api/v2/pairing/start` | public: ask the frame to show a code |
| `POST /api/v2/pairing` | public: pair with the code from the screen or the token of the QR code |
| `POST /api/v2/pairing/cancel` | display only: close the code |
| `POST /api/v2/pairing/forget` | display only: remove a paired device |
| `POST /api/v2/pairing/link` | display only: open the QR code for pairing |
| `POST /api/v2/pairing/link/close` | display only: close the QR code |
| `GET /api/v2/photos?offset=&limit=` | list of photos |
| `GET /api/v2/photos/<id>` | one photo with its position and main colours |
| `GET /api/v2/photos/<id>/image?size=` | the image file in the size asked for: `full`, `card` or `thumb` |
| `POST /api/v2/photos?name=` | upload a photo, the body is the image file |
| `POST /api/v2/photos/caption` | set place and date of an uploaded photo |
| `POST /api/v2/photos/delete` | delete uploaded photos |
| `POST /api/v2/slideshow` | pin a photo or release it |
| `POST /api/v2/settings` | change core settings |
| `POST /api/v2/plugins/<id>` | switch a plugin on or off, change its settings, permissions and place |
| `GET /api/v2/plugins/<id>/describe` | the checked description with its settings, for the settings page |
| `GET /api/v2/plugins/<id>/search?key=&q=` | hits for a `search` setting, looked up by the data part |
| `POST /api/v2/plugins/<id>/check` | check of a new entry of a list with `check` (an own feed) before it is stored, by the data part |
| `GET /api/v2/plugins/<id>/files/<name>` | a file the data part stored, for example a news picture |
| `GET /api/v2/places?q=` | place search for the place of the frame and for `place` settings |
| `GET /api/v2/countries` | the countries for the page "Country and region" and the question at the first start: current, suggested, offered and all, named in the language of the frame |
| `GET /api/v2/countries/<code>/effect` | which plugins that are on a change to this country would switch off, and which paused ones it would bring back. Nothing is stored |
| `GET /api/v2/about` | licences and sources |
| `POST /api/v2/device` | restart, shut down, wake the screen or let it rest, diagnosis report |
| `POST /api/v2/display` | display only: what it shows and which display part it switched off |
| `GET /api/v2/wifi/networks` | networks in range |
| `POST /api/v2/wifi` | connect to a network |
| `POST /api/v2/wifi/forget` | forget a known network |
| `POST /api/v2/clock` | set the clock by hand (local time of the device) |
| `GET /api/v2/time-zones` | the time zones to choose from |
| `POST /api/v2/update` | software update: check now, write a version from the card, say when the waiting one starts |
| `POST /api/v2/update/settings` | channel and automatic updates |
| `GET /` | the phone page. Not part of the API, but of the contract with the browser |
| `GET /remote/<version>/<file>` | a file of the phone page, under the version of the page so browsers can cache it |
| `GET /favicon.ico` | the icon of the phone page |

There is no route yet to add or remove a plugin of the user.

## Plugins at runtime

A plugin has a description (`plugin.json`), an optional data part (`source.py`) and a display part
(`Card.qml`, optional `Detail.qml`). How to write one is in [plugins.md](plugins.md). This section
says how the frame runs them.

The data part handles foreign data from the internet, so it is confined as if it were foreign code,
bundled or not:

- The service starts it as a process of its own for every fetch and search (`python3 -I
  .../frame_service/plugin_runner.py`). It hands over the request on standard input and reads one
  JSON answer from standard output. With `-I` the plugin cannot import the service. It gets the
  standard library and the kit `frame_kit`, nothing else.
- Limits per run: 30 s, 256 MB of address space, 8 MB per file, 16 MB and 500 entries in its own
  folder, and an answer whose `data` is at most 256 kB.
- On the device the runner locks itself in before it loads `source.py`: a network namespace without
  a network, a mount namespace in which settings, photos, the card and the files of other plugins
  are covered and only its own folder can be written, an IPC namespace of its own, then the user
  `aludra-plugin` without rights. If locking in fails, the data part does not run.
- The only way to the network is the broker in the service
  (`service/frame_service/plugins/broker.py`). It checks every connection against the hosts named
  under `network` in `plugin.json` and only connects to addresses on the internet, never to the
  device itself or the home network. The connection stays in the service. The data part holds one
  end of a Unix socket pair and the service passes the bytes through unread, so TLS runs from the
  data part to the source.
- A failed run costs nothing else. The plugin shows its last state or "no data" and everything else
  goes on.

The service keeps the result in memory and puts it into the state. Files the data part stored are
served under the `files` route above. The surfaces load nothing from the internet themselves.

The display part runs inside the display, in the same QML engine. It is loaded on its own, reaches
the network only through the service and reads files only from the folders of the plugins and the
program. A watchdog stops JavaScript that holds the display up for more than 5 s, and a display part
that does this twice or does not load is switched off until the user turns the plugin off and on
again. QML has no wall between components of one engine, so the permissions of a display part are a
promise of the frame to well-behaved plugins, not a lock. Installing a foreign plugin means trusting
its author.

What is enforced and how it is tested is listed in the [service README](../service/README.md).

Whether a plugin runs where the frame stands is decided by the service, never by a surface
(`service/frame_service/plugins/availability.py`). A plugin whose `regions` do not
name the country of the frame, or whose `area` does not hold its place, runs `elsewhere`: switching
it on is refused with `not_available_here`. When country or place change, the service switches off
every plugin that is on and runs elsewhere afterwards, remembers it, and switches it on again once
it fits, all in the same write as the change (`plugins/pausing.py`). Its settings stay. The state
carries for every plugin what the list of widgets needs (`api_v2/plugin_listing.py`), and the names
of countries and languages come from the service (`countries.py`, data of Unicode CLDR).

## Sealed system

`build/run.sh sealed` builds the system as a read-only image with two system slots and a separate
data partition. dm-verity checks every block that is read, and a changed block restarts the device.
An update writes the other slot and falls back to the old one if the new one does not report
healthy, see [updates.md](updates.md).
