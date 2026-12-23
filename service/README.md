# The service (`frame_service`)

The Python package that runs on the frame: photos, plugins, settings, system, and the API for
the display and the remote page. Standard library only. Structure and the routes of the
API: `docs/architecture.md`. The contract of plugins: `docs/plugins.md`.

## Layout

```
frame_service/
  __main__.py         entry point (`python3 -m frame_service`)
  app.py              builds and connects the parts, starts background work and the server
  paths.py            where files live; ALUDRA_* variables for tests
  device.py           device description (devices/<id>.json)
  settings.py         settings.json: core settings (checked, typed), plugins, their order
  settings_format.py  the layout version of settings.json, what a device keeps when a default changes
  secret_store.py     secrets.json (0600): known Wi-Fi networks and the secret settings of plugins
  known_networks.py   the known Wi-Fi networks: checks, order, bound of 16, the derived key
  document_store.py   a JSON document in memory and on disk, changed by one writer at a time
  card_files.py       the names of the files a user puts on the photo card; reader of the Wi-Fi file
  script_support.py   what shell scripts ask the package (rotation, Wi-Fi names, storing a Wi-Fi file)
  legacy_import/      the one-time import of the files of the first version (see below)
  files.py, write_window.py, journal.py, supervisor.py, net.py, context.py
  presence.py         which large view the display shows right now (`POST /api/v2/display`)
  converter_starter.py locks itself in, then becomes the image converter (ffmpeg, ffprobe)
  photos/             list, image cache, capture data, place names, uploads; the converter
                      (ffmpeg.py: ffmpeg locked in like a data part and within limits)
  pairing/            who may use the API: token of the display, pairing code, pairing link
                      (QR code), paired devices
  system/             screen, Wi-Fi (its starter wifi_start.py, the control socket supplicant.py,
                      connecting and forgetting wifi_attempt.py), clock, power button
                      (button.py: short, long, bounce), display unit (watchdog), status,
                      the signs of life for the watchdog of systemd (watchdog.py)
  plugins/            catalog, descriptions, setting values, workers, executor, connection
                      broker and its relay, kept values
  plugin_runner.py    runs one data part in a process of its own
  runner/frame_runner/ what the runner needs: confinement, network guard, broker messages
  kit/frame_kit/      the kit data parts may import (`from frame_kit import net, astro`); self-contained
                      (its `timed.fetch` is also how the core keeps the time limit of its own requests)
  server/             HTTP layer, access control, event streams, delivery of the remote page
  api_v2/             the routes of the API and how state and settings look in it
  about/              the texts of the page "Lizenzen und Quellen", one file per language (api_v2/about.py)
devices/              odys-winpad-x9.json
tests/                unit tests (./check unit)
```

## Running it on a computer

```sh
mkdir -p /tmp/frame/etc /tmp/frame/card /tmp/frame/run
ALUDRA_TEST=/tmp/frame ALUDRA_PORT=8765 ALUDRA_FONTS=rootfs/usr/local/share/aludra/fonts \
  PYTHONPATH=service python3 -m frame_service
```

`ALUDRA_TEST` puts all data below one directory and switches system commands off. Then
`http://127.0.0.1:8765/` is the page for phone and computer (`remote/page`) and
`http://127.0.0.1:8765/api/v2/state` the state. `ALUDRA_FONTS` names the directory of the fonts
(on the device `/usr/local/share/aludra/fonts`), `ALUDRA_REMOTE` another directory for the
page. `ALUDRA_DEVICE` names the device description (an id of `devices/` or the path of a JSON
file, by default `odys-winpad-x9`). It is read by the service and by the start logo
(`system/start_logo.py`), and an image for another device sets it for every unit in
`/etc/systemd/system.conf.d/` (`DefaultEnvironment=`). The other `ALUDRA_*` variables shorten limits for tests (`frame_service/paths.py`). The sources
of the plugins are redirected by the variables named in their `source.py`. No plugin is switched on
in an empty directory: `POST /api/v2/plugins/<id>` with `{"enabled": true}` or the page does that.

Tests: `./check unit` (this package and the plugins), `./check` (everything, `tests/README.md`).

## Data on the device

Two places, each named once in `frame_service/paths.py`: the data area (`DATA`) with the
settings in its folder `configuration/` (`CONFIGURATION`), and the card (`CARD`). Everything
that changes at runtime and outlives a restart lies on the data area, so that a later system
image can be read-only and be replaced as a whole (`docs/updates.md`). With
`ALUDRA_TEST=<directory>` they are `data/`, `data/configuration/` and `card/` below it.

Until 30.11.2026 settings and secrets lay in `/etc/aludra` (`OLD_CONFIGURATION`, `etc/` below
the test directory). `frame_service/data_area.py` moves whatever lies there into
`configuration/`, once, before anything reads it: `aludra-data.service` before the units of
the device (only while something lies there), and the service at its start, should the unit not
have run (it then starts the Wi-Fi again, as after the import below). Each file is copied whole
with its mode (`files.write_atomic`, the two places are mounts of their own and rename(2) does
not cross them), then the old one is removed. A run that finds both with the same content was
interrupted and removes the old one. A file the data area holds with other content stays, and the
old one is kept beside it as `<name>.old-<time>`. A step that fails stops the start of the
service, as the import does. `python3 -m frame_service.data_area` runs the move alone.

| File | Mode | Content |
|---|---|---|
| `/srv/aludra/configuration/settings.json` | 0600 | what the user chose, nothing secret, but with the place of the frame: readable for root only (an older file 0644, as on a migrated device, is closed when the service starts). Sections: `core` (the settings of `POST /api/v2/settings` under the same names and types: `interval_s`, `shuffle`, `fit`, `caption`, `transition`, `fullscreen`, `fullscreen_zoom`, `fullscreen_clock`, `fullscreen_schedule`, `fullscreen_from`, `fullscreen_until`, `fullscreen_held` (what the button of the frame asked for and until when, set by the service with `fullscreen_now`), `rotation`, `brightness`, `night_enabled`, `night_from`, `night_until`, `place`, `bar_side`, `main`, `country`, `country_decided` and `language_decided` (the user has answered the question about the country or the language, set by the service with every `country` or `language` it is sent), `country_paused` (the plugins the service switched off because country or place no longer fit, set by the service), `language`, `time_zone`, `place_names`, `place_names_decided` (the user has answered the question about place names, set by the service with every `place_names` it is sent, not a setting of its own in the API), `place_names_service`, and `pinned_photo`), `plugins` (per id: `enabled`, `settings` without secrets, `allow`) and `order` (ids as the user arranged them). A key that is missing has its default (`settings.defaults`, the rotation comes from the device description), a value that does not fit is ignored |
| `/srv/aludra/configuration/secrets.json` | 0600 | `wifi` (the known networks, most recently connected first, at most 16: `ssid`, `password` (`""`: open), `hidden`, `last_connected` (Unix seconds, 0: never yet)) and `plugins` (per id the values of its settings of type `secret`). `card_wifi_forgotten` once the network of the card's Wi-Fi file was forgotten: the SHA-256 of what that file names (`card_files.wifi_mark`, no password), so that the file is not taken again until it changes. Nothing else holds a secret. Nothing in it is sent to a surface |
| `/srv/aludra/photos/` | | uploaded photos, already shrunk |
| `/srv/aludra/thumbs/`, `meta/` | | per uploaded photo, under its file name: thumbnail, capture data and caption (`taken`, `lat`, `lon`, `place`, `date`) |
| `/srv/aludra/cache/` | | shrunk copies of the photos (full, `-k` card, `-t` thumbnail) |
| `/srv/aludra/incoming/` | | uploads in progress |
| `/srv/aludra/place-names.json`, `place-requests.json` | | place names per region. How many were asked for today |
| `/srv/aludra/plugins/` | | plugins the user added |
| `/srv/aludra/paired-devices.json` | 0600 | the paired phones and computers, at most 32: id, kind, when paired, and the hash (SHA-256) of their token, never the token itself (`pairing/devices.py`) |
| `/srv/aludra/plugin-kept/<id>.json` | 0600 | what a data part keeps across restarts (`keep`, up to 64 kB). Written once an hour if changed and when the service stops |
| `/srv/aludra/starts.jsonl`, `end.json` | | the boot record (`system/boot_record.py`): one line per start of the service, the last 50, saying how the run before ended. The end marker of the running run, written once when it ends in order (restart or shutdown asked for, SIGTERM) or when its battery is nearly empty. Nothing of it is written regularly |
| `/srv/aludra/start-duration.json` | | how long the last five starts of the device took until the display showed its first photo (`system/start_duration.py`), one write per boot. The bar of the start logo fills against it |
| `/srv/aludra/clock` | | the clock stamp (`system/clock_stamp.py`): an empty file whose modification time is a time the network gave the clock, written once it did and then once a day. `aludra-restore-clock` hands it to systemd-timesyncd before it starts (its drop-in), so that the clock starts no earlier, also after the battery ran empty. The file of timesyncd itself lies in memory (`/var`) |
| `/run/aludra/plugin-files/<id>/` | | files of data parts (news pictures). In memory |
| `/media/card` | | the photo card or stick, mounted `ro,nosuid,nodev,noexec,nosymfollow`. Links on it are no photos (`PhotoLibrary.read_card`). Files on it that mean something to the frame: `docs/getting-started.md` |

Both JSON files are written through a new file that is renamed over the old one
(`files.write_atomic`), inside the write window of the write-protected system.

A photo is named independently of where the two photo directories lie: `internal:<file name>` or
`card:<path below the card>` (`PhotoLibrary.name`). The pinned photo is stored as this name. The
id of a photo in the API is `sha256(name)[:16]` plus `sha256("<mtime_ns>|<size>")[:8]`, the file
of a shrunk copy `sha1("<name>|<mtime_ns>|<size>")` plus the variant. Moving the data directory or
the mount point of the card therefore invalidates neither.

Shell scripts never read these files. They ask the package: `python3 -m
frame_service.script_support rotation | wifi-names | store-wifi <folder> <configuration directory> | starts`
(`ask_service` in `common.sh`). The Wi-Fi unit starts `python3 -m
frame_service.system.wifi_start`, which writes the configuration of wpa_supplicant into memory
(keys derived, never a password) with every known network of `secrets.json`, the most recently
connected one with the highest `priority` and `scan_ssid=1` for hidden ones, plus the network
of the Wi-Fi file on the card if the device does not know it, and then becomes wpa_supplicant.
While it runs, the service changes its networks over the control socket (`ADD_NETWORK`,
`SET_NETWORK`, `SELECT_NETWORK`, `ENABLE_NETWORK all`, `REMOVE_NETWORK`) instead of writing a new
configuration: a restart or `RECONFIGURE` would drop the connection that is up. A network is
stored when wpa_supplicant reports the connection to it as `COMPLETED` within 25 s. The secrets
file and the configuration of the next start therefore always name the same networks. The network of
the card file is stored the same way once the status shows the frame connected to it (`Wifi.status`).
Keys are WPA2 keys (`psk`) only: the Wi-Fi driver of the tablet (r8723bs) implements the connection
itself and offers wpa_supplicant no SAE, so a network that admits only WPA3 cannot be joined. A scan
remembers for ten minutes which networks admit only WPA3 (`SAE` and no `PSK` in the flags of every
access point of the name). `Wifi.connect` refuses those with `Wpa3OnlyError`, which the route turns
into `400 wpa3_only` with a sentence, instead of an attempt that ends after 25 s without a word.

### Import of the first version

A device that ran the first version (or the rebuild before this layout) holds
`einstellungen.txt`, `frame.json`, `aktien.json`, `wlan.txt` in `/etc/aludra` and German
names in `/srv/aludra`. They are moved onto the data area first (above), then
`frame_service/legacy_import` converts them in place, once: the
service runs it at every start before it reads anything (it does nothing without such files), and
`python3 -m frame_service.legacy_import [--configuration DIR] [--data DIR] [--card DIR]
[--plugins DIR]` runs it without the service (status 1 and `legacy import failed: …` on the error
output if a step failed).

What becomes what:

| Before | After |
|---|---|
| `einstellungen.txt`: 16 lines of the core (`dauer`, `zufall`, `anpassung`, `uebergang`, `bildinfo`, `drehung`, `helligkeit`, `nacht_an`, `nacht_von`, `nacht_bis`, `ort_name`, `ort_lat`, `ort_lon`, `spalte_seite`, `haupt`, `foto_fest`) | `core` of `settings.json` |
| `einstellungen.txt`: 12 lines of the widgets (`uhr`, `wetter`, `himmel`, `nachrichten`, `aktien`, `muell`, `nachrichten_ar`, `news_kat`, `waehrung`, `aktien_liste`, `muell_strasse`, `muell_name`) | `plugins` of `settings.json`: `enabled` of clock, weather, sky, news, stocks, waste. Settings of news (`arabic`, `category`, `region`), stocks (`currency`, `symbols`), waste (`street`) |
| `einstellungen.txt`: `grafik` | dropped on purpose: it switched the graphics acceleration of the browser of the first version |
| `aktien.json`: `schluessel`, `namen` | the secret `key` of stocks in `secrets.json`. The labels of its `symbols` |
| `frame.json`: `core`, `plugins`, `order` | the same sections of `settings.json`. Values of `secret` settings go to `secrets.json` |
| `wlan.txt`: `ssid`, `passwort` | the first (and only) entry of `wifi` in `secrets.json`, never connected yet |
| `fotos/`, `eingang/`, `orte.json`, `orte-abfragen.json`, `letztes-update` | `photos/`, `incoming/`, `place-names.json`, `place-requests.json`, `last-update` |
| `meta/*.json`: `zeit`, `ort_hand`, `datum_hand` | `taken`, `place`, `date` |
| `cache/`: copies named after the absolute path of the photo | the same files, renamed to the names of today (nothing is shrunk again) |
| `foto_fest` (`intern:/…/x.jpg`, `karte:/fotos/…`) | `pinned_photo` (`internal:x.jpg`, `card:…`) |
| `thumbs/`, `plugins/`, `plugin-kept/`, `update.log` | unchanged |
| files ending in `.neu` (interrupted writes) | removed |

Precedence: where `frame.json` holds a value it wins (per core key, per plugin `enabled`, each
setting, `allow`, and `order`). The files of the first version fill in what it lacks. Without
`frame.json` the device ran nothing but the first version, so its widgets are set up as that
version showed them (clock and weather on unless a line says otherwise). The settings of a plugin
the device does not have go to `secrets.json` as a whole: nothing says which of them are secret.

Safe to interrupt and to repeat at every step:

1. The data directory first. Each step is one rename, or one small file written anew and renamed
   over the old one. Done twice it changes nothing.
2. `secrets.json`, then `settings.json`, both made from the old files alone. `settings.json` is the
   mark of completion: while it is missing, a run starts over and arrives at the same content.
3. Only then are the old files removed. A run that finds `settings.json` beside old files was
   interrupted here and just removes them. (So never put a `settings.json` beside old files before
   the import has run.)

A file that is there and cannot be read stops the import, and with it the start of the service:
the frame must not come up with defaults and remove what it could not read. No file is ever
modified in place and no mode, owner or time of an existing file is changed
(`legacy_import/disk.py`), so the import may run on a copy of the old directories made of hard
links and leaves the original as it was. `service/tests/test_legacy_import_edges.py` proves it on
content, mode, owner, modification time and inode of every file.

The shrunk copies of the photos on the card are renamed when the card can be read. If it is not
in when the import runs (the service does not wait for the card), `legacy-card-names` in the data
directory remembers the old mount point and the copies are renamed at the first reading of the
card. If the service itself imported Wi-Fi credentials, it restarts the Wi-Fi unit, which has
started beside it and found none.

## How far data parts are confined

Who is trusted (the same in `docs/architecture.md`): the bundled plugins are part of
this project and reviewed with it. A data part still handles foreign data from the internet, so
it is confined as if it were foreign. A plugin of the user is code of a stranger. There is no way
to add one yet (the remote page has no route for it).

| Limit | State |
|---|---|
| process of its own per fetch and search, started with `python3 -I` | enforced, tested |
| time limit 30 s, and nothing of a run outlives it. The first process of the data part's process namespace takes a session of its own before `source.py` is loaded, so no signal of the data part reaches its starter (which runs under the same account, and `kill(0, …)` would otherwise end it while the data part runs on unwatched). In the same step it sends a pidfd of itself to the service through a Unix socket. At the end of every run, in time or stopped at the limit, the service kills that first process through the pidfd, which ends everything in the namespace whatever became of the starter, and then the whole process group of the starter (before the starter is collected, so its number cannot have gone to another process). The image converter is ended the same way (`photos/ffmpeg.py`) | enforced, tested as root in the tools container (`test_plugin_confinement.py`, `test_converter_confinement.py`: a data part signals its group, tries to leave the session and sleeps past the limit, and its starter lives and the run ends at the limit. With the first process left in the session of the starter, the starter dies and the pidfd alone ends the run. The counter-proof without session and pidfd leaves the data part running after the limit) |
| processor time 35 s (`RLIMIT_CPU`, time limit plus 5 s): a busy run whose service died before it (it lives in a session of its own and is not ended with the service) is ended by the kernel | enforced, tested (`test_plugin_runner.py`). A sleeping run of a dead service is not ended by it but by systemd: whenever `aludra.service` has ended, `ExecStopPost` stops `aludra-plugins.slice` and `aludra-convert.slice` with every scope in them (the unit tested as text, `tests/system/test_units.py`, the effect on the device only) |
| output: only one JSON answer up to 400 kB is read, `data` up to 256 kB | enforced, tested |
| address space 256 MB (`RLIMIT_AS`) | enforced on Linux, but macOS does not apply it, so `test_plugin_limits.py` runs there in the tools container: 8 threads each with a request of the kit fit with room to spare, and the same run with the stacks (8 MB) and arenas of the system fails with "can't start new thread", as the news did on the tablet. Every bundled data part, run by the service against the stand-ins of its sources, stays below 60 % (measured: 7 to 15 %) |
| what a run used: the starter reports the most address space (`VmPeak`) and threads, the executor the duration | a run above 60 % of the address space is named in the journal (`plugin <id>: fetch took … s, address space at most … MB (…%) of 256 MB, … threads at most`), so the diagnosis report shows it. In test mode with `ALUDRA_TEST_USAGE` every run |
| file size 8 MB (`RLIMIT_FSIZE`), 16 MB and 500 entries per plugin in `files_dir`, directories counted like files, at most 16 levels deep. The service counts after each run (fetch and search) and about every quarter second while one runs, but not while it answers the broker of that run, which can take up to 15 s for one connection. A tree that cannot be counted completely counts as too much. What is beyond the limit is removed, all of it, and the run has failed | enforced, tested (`test_files_limit.py`) |
| the same limit, whatever the service is doing: when the service is root, `files_dir` is a tmpfs of its own per plugin with 20 MB and 512 entries (`plugins/files_mount.py`, a little above the limit, so that a data part within the limit never meets the end and one beyond it is still seen by the count and tidied up). The write that would go beyond fails with `ENOSPC` | **enforced by the kernel when the service is root**, tested as root in the tools container (`test_plugin_files_confinement.py`: with the count of the service switched off, a data part that writes 36 MB or 600 files as fast as it can is refused by the kernel, while the same data part in a plain directory stores everything). If the kernel refuses the mount, the journal says so once (`is not bounded by the kernel`) and the count alone holds |
| the channel to the broker: the executor waits at most 1 s for the rest of a message or for room for its answer, then gives the channel up, so the time limit holds | enforced, tested (`test_plugin_channel.py`) |
| environment reduced to `PATH`, `LANG`, `TZ`, `HOME`, `TMPDIR` (both `files_dir`) and `MALLOC_ARENA_MAX=1` (glibc otherwise reserves 64 MB of address space per thread, for a moment twice that, so the 256 MB above held four threads. With two arenas the first thread took a data part from 31 to 159 MB, with one 33 threads took 75 MB). Thread stacks of 1 MB | enforced, tested |
| own user `aludra-plugin`, no supplementary groups, `no_new_privs`. At most 32 tasks (processes and threads) per run in a scope of its own in `aludra-plugins.slice` (`systemd-run --scope`, `TasksMax`), all data parts together at most 512 MB of memory and 512 tasks (the slice). 512 tasks of the plugin user (`RLIMIT_NPROC`, per account) as a backstop. Before, 32 for the account counted the threads of every data part together, and after a wake-up eleven data parts and two searches failed with "can't start new thread" | per run and slice: on the device only (systemd), the command line and the unit tested (`test_plugin_runner.py`, `tests/system/test_plugin_slice.py`), a run through a stand-in of `systemd-run` confined as usual. All data parts and two searches at once as one account, and the counter-proof with 32 for the account, tested as root (`test_plugin_concurrency_confinement.py`) | enforced when the service is root: the runner starts as root, confines itself (below) and then changes to that user before it loads `source.py`. Without the user no data part runs at all (before: it ran as root) |
| network only to the hosts named in `plugin.json` | **enforced by the kernel when the service is root**: the runner moves into a network namespace of its own, which has no network device. Its only way out is the connection broker in the service (`plugins/broker.py`): the guard in the runner (`frame_runner/guard.py`) hands every `connect` there, the broker checks the name, resolves it, refuses addresses that are not on the internet (loopback, home network, link-local, multicast, addresses that carry one of these: a declared name must not lead to the router or the API of the frame), and connects. The connected socket stays in the service: the data part gets one end of a pair of Unix sockets, and a thread of the run carries the bytes between that end and the source without reading them (`plugins/relay.py`, TLS runs from the data part to the source as before). A TCP socket in the hands of a data part would keep the network namespace of the service: cut loose with `connect(AF_UNSPEC)` it connects to anything the service reaches, or listens on a port of the device, without any right (that is how it was at first). The end of a Unix pair leads nowhere but to its other end. Only a host name in the strict sense (parts of `a-z 0-9 -`, each up to 63 characters) fits an entry: a name with a NUL byte, which the resolver would cut short, is refused before it is looked up (`frame_kit/hosts.py`). Code that gets around the guard (`_socket`, `ctypes`) finds no network. Tested as root in the tools container (`test_plugin_reconnect_confinement.py`: a confined data part cuts a granted connection loose and tries to connect it to another port of the machine and to listen. Both fail and nothing arrives at the other port. The counter-proof hands over the TCP socket as before, and both succeed). In test mode and when the service is not root the guard alone checks the name, which catches mistakes only. The relay is the same there |
| no access to photos, settings, the card or the files of other plugins | **enforced by the kernel when the service is root**: in a mount namespace of its own an empty read-only file system covers `/etc/aludra`, `/srv/aludra`, `/media/card`, `/tmp`, `/var/tmp`, all of `/run`, `/dev/shm` and `/dev/mqueue` (`Paths.hidden_from_plugins`). The plugin's own folder and its `files_dir` are bound back. The rest of the system stays visible |
| storing only in `files_dir`, nothing that outlives the run | **enforced by the kernel when the service is root**: every mount of the namespace is made read-only (`mount_setattr(2)`, recursively), only `files_dir` stays writable (without programs), also while the write window has opened the root. SysV shared memory and message queues lie in an IPC namespace of the data part's own and are gone with it. Tested (`test_plugin_storage_confinement.py`: the data part lists every mount it could write and every folder below it, only `files_dir` is there) |
| no Unix sockets of the system (journal, D-Bus, the resolver of systemd, which would carry names past the broker) | **enforced by the kernel when the service is root**: the sockets with a path lie in `/run`, which is covered. Abstract sockets belong to a network namespace, so those of the device are out of reach. Tested (`test_plugin_confinement.py`) |
| the local API and the home network | closed when the service is root: the network namespace has no loopback that works, the broker never connects to this machine or to an address that is not on the internet, and a data part holds no socket of the service's network that it could connect anew (the row "network" above) |
| the folder of the plugin (`request["plugin_dir"]`) can be read by the data part | bundled plugins: the image build copies them to `/usr/local/lib/aludra/plugins`, makes them root's and readable for everyone (`build/build.sh`). A user plugin below `/srv/aludra/plugins` is bound back into the cover. Whoever builds the way to add one has to set the same modes |

Not confined, and why that is accepted: `/proc` shows the processes of the device (but the
runner of a data part is not dumpable, and the files of other users' processes stay closed). Data
parts running at the same moment share the one plugin user, but none can send a signal to
another: each is process 1 of a process namespace of its own, and `kill(2)` knows only the
numbers of that namespace (`test_plugin_confinement.py`). A name lookup of the broker is given up when the
time of the request is over (lookup and connection share it). The lookup itself goes on in one of
four threads of the service until the resolver of the device gives up.

What the relay costs: every byte of a data part crosses the service once more (two copies, one
thread per run that has a connection, at most 64 kB waiting per direction). Measured on the
development machine: about 2 ms of processor time per megabyte. A request of the kit moves
200 kB unless a data part asks for more, so even ten times that cost on the Atom stays below the
start of the Python process of the run. Not yet measured on the tablet.
A filter of system calls (seccomp) in the starter would cost nothing per byte, but needs a table
of call numbers per processor architecture (and `socketcall` on 32 bit), has to be kept up with
every new way to open a connection (`io_uring`), and leaves the socket of the service's network,
with what `ioctl` tells about its interfaces, in the data part.

How it is tested: `service/tests/test_plugin_network.py` (guard and broker, also a data part that
asks the broker past its guard), `service/tests/test_plugin_network_addresses.py` (which
addresses count as the internet), `service/tests/test_plugin_relay.py` (bytes and endings both
ways, what the broker hands over is a Unix socket), `service/tests/test_plugin_runner.py` (the order the runner gets
as root), `service/tests/test_plugin_confinement.py`: as root on Linux, otherwise by itself in the
tools container with the right to create namespaces (`display/tools/container.sh --namespaces`,
Debian trixie with Python 3.13 like the device), a data part as `nobody` that reads the covered
photo, settings, another plugin's file and `/tmp` (all missing), writes its own files, reads its
own folder, fails to connect past the guard and to Unix sockets of the system, and a data part
that leaves the group of the starter is ended at the time limit all the same. Seen once by hand in the same container: a data
part reached `api.open-meteo.com` through the broker, was refused `example.com` and `1.1.1.1`
(named in the journal), and found the network unreachable through `_socket`. The run took 1.4 s
with the request. **Not yet seen on the tablet**: the cost of the namespaces on the Atom
(expected: a few milliseconds per run, to be measured) and the effect with the real image.

## On the device

The image build (`build/build.sh`) installs the package to `/usr/local/lib/aludra/service`,
the plugins to `/usr/local/lib/aludra/plugins`, the page to
`/usr/local/lib/aludra/remote/page`, and creates the users `aludra-plugin` (data parts)
and `aludra-convert` (the converter). The converter is locked in by the same code as a data
part (`converter_starter.py`, `frame_runner.confinement`): namespaces of its own for network,
mounts, processes and SysV memory, an empty read-only file system over `/etc/aludra`,
`/srv`, `/media`, `/run`, `/tmp`, `/var`, `/dev/shm`, `/dev/mqueue`, `/proc`, `/home`, `/root`,
`/boot` and `/mnt` (`Paths.hidden_from_converter`), every mount read-only, nothing bound back:
its picture and its output are open files the service hands over. Each run gets a scope of its
own in `aludra-convert.slice` (at most 768 MB of memory in use, 1024 tasks). Tested as root
in the tools container (`test_converter_confinement.py`: a stand-in of ffmpeg reports what it
sees and reaches, the same stand-in unconfined sees it all, the real ffmpeg converts a PNG and
a HEIC in tiles from and into covered folders). The scope needs systemd and is only tested as a
command line. Cost, measured in the tools container (29.11.2026, 200 starts each): the starter
takes 8 to 12 ms where `unshare` and `setpriv` took 2 to 3 ms, of which 4 ms are the start of
Python. A HEIC photo starts it twice (tiles, then the picture). On the tablet (JPEG 0.6 s, HEIC
1 s before) it is to be measured, with the cost of `systemd-run`. The unit
`aludra.service` starts the package (`python3 -m frame_service`). To bring a changed
service onto a running device without a new image (from the project directory on the computer. The
system is write-protected, so open it first). This works only on a device with the older layout of
one system partition and your own SSH access. The sealed system is read-only and checked block by
block: a changed service comes with an own build of it ([own-software.md](../docs/own-software.md)):

```sh
ssh root@aludra.local 'mount -o remount,rw /'
rsync -a --delete --exclude tests --exclude __pycache__ service/frame_service service/devices \
  root@aludra.local:/usr/local/lib/aludra/service/
rsync -a --delete --exclude tests --exclude __pycache__ --exclude '*.qml' plugins/ \
  root@aludra.local:/usr/local/lib/aludra/plugins/
rsync -a --delete remote/page root@aludra.local:/usr/local/lib/aludra/remote/
ssh root@aludra.local 'python3 -m compileall -q /usr/local/lib/aludra/service /usr/local/lib/aludra/plugins;
  mount -o remount,ro /; systemctl restart aludra'
journalctl -u aludra -b    # the journal of the service
```

The data of a device of the first version are imported at the first start (above). A device
that runs the software from before the rename is moved over by the migration tool
(`migration/aludra_migrate`, built into a bundle by `build/migration_bundle.py`). It runs this
import on a copy of the old data. The steps: `docs/updates.md`.

The API answers only the display and paired browsers (`docs/architecture.md`). On the device
itself a request speaks as the display with its token:

```sh
ssh root@aludra.local
alias api='curl -H "Authorization: Bearer $(cat /run/aludra/display-token)"'
api http://127.0.0.1/api/v2/state
```

Waste collection needs two settings the first version had built in (on the device, with `api`):

```sh
# the calendar (first part of the host name of its Abfall-Navi) and the town
api -H 'Content-Type: application/json' -d '{"settings": {"provider": "<id>"}}' \
  http://127.0.0.1/api/v2/plugins/waste
api 'http://127.0.0.1/api/v2/plugins/waste/search?key=town&q=<first letters>'
api -H 'Content-Type: application/json' \
  -d '{"settings": {"town": {"value": "<id from the search>", "label": "<name>"}}}' \
  http://127.0.0.1/api/v2/plugins/waste
```

## What to check on the device, in this order

1. After a start the page comes up, `journalctl -u aludra -b` shows no traceback and no
   line `data parts of plugins run as root`.
2. Slideshow, upload, caption and deletion of a photo. Card in and out. The image cache made
   before an update is reused (no long shrinking afterwards).
3. Every widget shows data. `api http://127.0.0.1/api/v2/state` lists the plugins that are switched on with
   `status` `ok` (waste after the settings above).
4. `ps -o user,args -C python3` during a fetch (or `journalctl`): the runner runs as
   `aludra-plugin`. `ls -la /run/aludra/plugin-files/news` fills with pictures.
5. Brightness, night rest, wake by touch, rotation (the display turns without a restart),
   power button, Wi-Fi scan and change, setting the clock. The power button acts like on a
   phone: a short press switches the screen off at once and the
   next one on again. A tap on the dark screen does nothing. Held, the question "Aludra
   ausschalten?" stands after about a second, while the button is still held. A short press
   then closes it and switches the screen off. In the night rest a short press wakes the
   screen for two minutes and the next one switches it off. Held with the screen off, it comes
   on with the question. The screen stays off when the night rest ends. Held for 5 s nothing
   else happens (logind leaves the key alone). Held for 10 s the tablet switches itself off.
6. Load: `top` over ten minutes. The service at rest and during the fetches every 5 to 20
   minutes (a process per fetch was measured on the device with 0.23 s of processor time).
   Memory of `/run` (`df -h /run`) after a day.
7. Watchdog: make the display stop asking for the state (suspend its process with
   `kill -STOP`) and see it restarted after about 150 s. The nightly refresh at 4 o'clock.
   The service itself: `kill -STOP $(systemctl show -p MainPID --value aludra)`. After at
   most three minutes systemd restarts it (`journalctl -u aludra`: "Watchdog timeout").
8. After the first start on the data of the first version: `journalctl -u aludra -b`
   lists the steps of the import (`import of the first version: …`) and no failure.
   `/srv/aludra/configuration` holds `settings.json` (0600) and `secrets.json` (0600) and none
   of the four old files, `/etc/aludra` is empty. Settings, plugins, captions and the pinned
   photo are as before. With the card in, `ls /srv/aludra/cache | wc -l` is the same before
   and after and the journal shows no shrinking. `/srv/aludra/legacy-card-names` is gone once
   the card has been read. The Wi-Fi connects (the service restarts the Wi-Fi unit after the
   import). A second start imports nothing.
9. A week without anything unusual.
10. What plugins keep across restarts (built with the kit for plugins, not yet seen on the
    device): with `fuel` switched on and fetching, `systemctl restart aludra` leaves
    `/srv/aludra/plugin-kept/fuel.json` (mode 0600) and the course of the prices is still
    drawn afterwards. `mount | grep ' / '` shows `ro` again at once. The journal
    holds no line `kept values of plugins`. After an hour of running the file is written without
    a restart. Switching `fuel` off removes the file.
11. `min_gap_s`: stepping the radius of `fuel` several times in a row causes one request, not
    one per step (`journalctl -u aludra -f` while doing it).
12. Live mode (not yet seen on the device, no bundled plugin declares `live_interval_s` yet): with
    such a plugin, `journalctl -u aludra -f` shows its fetches at the live interval while
    its large view is open, and at the regular one again after closing it, after ten minutes,
    during the night rest and behind the settings. On the device,
    `api -H 'Content-Type: application/json' -d '{"detail": null}' http://127.0.0.1/api/v2/display`
    answers `{"ok": true}`.
13. Clock rates (`system/clocks.py`, values in `devices/odys-winpad-x9.json`, `performance`): after a
    start `systemctl status aludra-clocks` is `active (exited)` with the line `clock rates: apply,
    5 floors set`. `cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_min_freq` shows 1333000 four
    times and `cat /sys/class/drm/card0/gt_min_freq_mhz` 500. In the night rest or with the screen
    switched off they show the hardware minimum (`cpuinfo_min_freq`, `gt_RPn_freq_mhz`), when the
    screen is on again the raised values. The journal of the service holds no line `clock rates`.
    Measure with `display/tools/measure_views.py` (see its docstring. Copy it to `/root`, `/run`
    is mounted without the right to execute. `python3 /root/measure_views.py --seconds 20` or
    `--views photos,news`): it opens every large view in turn and prints per view frames per
    second, gaps between frames (`>33`, `stut`), the load of display and service, the memory of the
    display (RSS, PSS), the clock of processor and graphics and the temperature. Expected against
    the measurement before (owner, 500 MHz / 187 MHz): slideshow `>33` 0 instead of 44 per 20 s,
    news 1 instead of 14, display load 26-31 % instead of 36-46 %, temperature about 59 °C. The
    display unit sets `MALLOC_ARENA_MAX=2`: the PSS of the display should be about 70 MB below a
    run without it (measured in the container, not yet on the device).
14. Pairing: `ls -l /run/aludra/display-token` shows
    `-rw-r----- root aludra`. The display shows the slideshow (its token works, the journal of
    `aludra-display` has no line `cannot read`). A phone that opens the page sees "Mit Aludra
    koppeln", the frame shows the code large. In the night rest the screen stays dark and
    the code appears after a tap, the page says so. After the code
    the settings appear and stay after closing the browser. `curl http://127.0.0.1/api/v2/state`
    without the token answers `401`. Under "Allgemein" › "Gekoppelte Geräte" the phone is listed.
    Removing it sends the page back to the code. After `systemctl restart aludra` the
    display goes on without a restart of its own.
15. The converter: `ps -o user,args -C ffmpeg` while photos of a card are shrunk shows
    `aludra-convert` with `-f <demuxer> -codec_whitelist <decoders>` in its arguments.
    `ls -l /proc/<pid>/ns/net /proc/<pid>/ns/mnt /proc/<pid>/ns/pid` differ from those of the
    service. `grep NoNewPrivs /proc/<pid>/status` is 1. `nsenter -t <pid> -m ls /run /srv /media
    /tmp /proc /etc/aludra` lists nothing. `systemctl status aludra-convert.slice` shows a
    scope "Aludra image converter" while it runs, and `systemctl show -p MemoryMax
    aludra-convert.slice` 805306368. The journal holds no line `the converter does not run`,
    `not started confined`, `unconfined` or `without limits`. JPEG, PNG, HEIC and the largest
    photo at hand (48 megapixels if there is one) are converted, which shows that ffmpeg on
    x86 needs nothing of what is covered (`/proc` above all) and stays below the memory of the
    slice. The time per photo is noted next to the one before (JPEG 0.6 s, HEIC 1 s). A HEIC photo from an iPhone is shown whole (not one square of
    it) and upright, also one taken in portrait: whether ffmpeg 7.1 reports the turn of a photo in
    tiles (`photos/tiles.py`, TURNS) was only tested with a made-up description, not a real photo.
