# Display

The surface on the tablet: a Qt Quick program that shows the state of the service
(`GET /api/v2/state`) directly on the display, without a browser and without a window system.
What it may rely on is `docs/architecture.md`.

The main surface is there in landscape and in portrait (which of the two applies follows from
the area after the turn of the screen). The settings and the on-screen keyboard exist for both
shapes as well: wide (sidebar and section) and narrow (first the list of the sections, then a
section). Which one is decided in one place, `SettingsSheet`, from the shape of the sheet itself.

## Layout

```
src/                 start program (C++): window, fonts, what QML may reach, the event stream of
                     the service and a clock for durations that does not jump when the clock of
                     the device is set (module `Frame.Host`; plugins get the clock through
                     `Device.elapsedMs()`), measuring aid
qml/app/             the frame: Main (the window and the start view, nothing more, so that the
                     first frame comes at once), App (loaded in the background: the state,
                     Surface for the turn of the screen, Stage), slideshow, widget bar, dock
                     (the symbols of the widgets with a large view and of the settings), stack,
                     large view, controls, ConfirmDialog (the box for a question: switching off,
                     pairing, place names, and SheetDialog in the settings)
qml/app/settings/    the settings: sheet, list of the sections, page stack, one file per page,
                     and what the pages share (requests, changes on their way, descriptions)
qml/Frame/           module `Frame`, the only thing plugins import besides QtQuick:
                     Style (design values, the arrangement per shape of the screen), Texts, Label,
                     Card, RowList, RoundedImage, TouchArea, PillChoice, Revealed, ChartLine,
                     ChartAxes, ChartArea, ChartPin, ChartBars, Credit, QrCode, Sphere, StarMark ...
                     and the building blocks of the settings: ListGroup, ListRow, SwitchRow, Toggle,
                     Slider, SegmentedControl, Stepper, InputField, SearchField, Keyboard ...
tests/               mock service, test harness and tests (logic/, gpu/, real/, units/); FrameTest/ is the
                     module the tests of the plugins import (PluginTestCase)
tools/               container, build, check, check of one plugin, comparison with the reference
                     pictures, measuring the large views (measure_views.py) and the photos with
                     their slow zoom (measure_photos.py) on the device
../plugins/<id>/     display parts of the plugins: Card.qml, Detail.qml, <Name>Look/Words/Model.qml,
                     and in tests/ what the checks here need of a plugin: example data and views
```

The frame knows no plugin by name. It reads the list in the state, compiles `Card.qml` and
`Detail.qml` of each enabled plugin on its own, and leaves out what does not load. The checks
know none either: mock service, layout check and pictures take every plugin from `plugins/`
with the example `data` and the views it brings in its own folder (`tests/mock_views.py`).

## Settings

A tap on the settings symbol at the end of the dock opens the sheet
(`qml/app/settings/SettingsSheet.qml`). The large view of a widget has a settings symbol of its
own, which opens the sheet at the page of that widget (`Stage.openPluginSettings`). The sheet is
built when first opened. While it covers the picture everything behind it rests (`Stage.covered`).

- A page is a `SettingsPage` (a column that scrolls) made of `ListGroup`s with rows. Pages are
  created by name through `SettingsHost.push("<File name without .qml>", properties)` and get the
  host: state, requests (`SettingsClient`), changes on their way (`Edits`) and the descriptions of
  the plugins.
- A change shows at once, is sent 350 ms later together with the other changes of that moment
  and is taken back with a hint if the service refuses (`Edits`). Of the core settings and of
  each plugin one request is on its way at a time. A later change waits for its answer, so an
  older one never arrives after it.
- The section "Widgets" knows no plugin by name. The list comes from the state, the page of a
  plugin (`PluginPage`, `PluginSetting`) from `GET /api/v2/plugins/<id>/describe` alone. Which
  form a type of setting gets is listed at the top of `qml/app/settings/PluginSetting.qml`.
- The keyboard (`Frame/Keyboard.qml`) writes to the field named by `InputFocus.field`. Keys act
  on touch-down and every finger counts on its own (`MultiPointTouchArea`).

## Building

```sh
display/tools/build.sh
```

builds for the device (Debian trixie, amd64, Qt 6.8.2) in a container and writes
`display/dist/usr/local/lib/aludra/{display,plugins}`, to be copied to the root of the device.
Only Docker is needed. On a Debian trixie machine with the packages of `tools/Dockerfile` it
builds without. Shaders are baked ahead of time (`tools/bake-shaders.sh`) and checked in.

## Packages on the device

```sh
apt-get install --no-install-recommends \
  libqt6quick6 libqt6quickshapes6 libqt6network6 \
  qml6-module-qtquick qml6-module-qtquick-window qml6-module-qtquick-shapes \
  qt6-qpa-plugins
```

`qt6-qpa-plugins` holds `eglfs` with `eglfs_kms`. Tried in a bare `debian:trixie` (amd64) with
exactly these packages: the program starts, draws (offscreen) and, as `eglfs`, gets as far as
looking for the display. Needed as well and already on today's image: `libgl1-mesa-dri`,
`libegl1`, `libgbm1`, `libinput10`. Not needed: `qml-qt6`, `qt6-wayland`,
`qml6-module-qt-labs-folderlistmodel` (the prototype used them).

## On the device

The image build (`build/build.sh`) installs the display to `/usr/local/lib/aludra/display`
(from `display/dist`, so run `display/tools/build.sh` before it), the packages above and the unit
`aludra-display.service`, which it enables.

To bring a changed display onto a running device without a new image (from the project directory
on the computer, after `display/tools/build.sh`). This works only on a device with the older
layout of one system partition and your own SSH access. The sealed system is read-only and
checked block by block: a changed display comes with an own build of it
([own-software.md](../docs/own-software.md)):

```sh
ssh root@aludra.local 'mount -o remount,rw /'
rsync -a --delete display/dist/usr/local/lib/aludra/display/ \
  root@aludra.local:/usr/local/lib/aludra/display/
rsync -a --delete --exclude tests --exclude __pycache__ plugins/ \
  root@aludra.local:/usr/local/lib/aludra/plugins/
ssh root@aludra.local 'chmod 755 /usr/local/lib/aludra/display/aludra-display;
  mount -o remount,ro /; systemctl restart aludra-display'
journalctl _COMM=aludra-displa -b  # what the display logs
```

The service watches the unit: a display that stays silent for 150 s is restarted, and once a night
it is restarted for a refresh. A new rotation needs no restart.

What the unit does:

```sh
QT_QPA_PLATFORM=eglfs QT_QPA_EGLFS_INTEGRATION=eglfs_kms QT_QPA_EGLFS_HIDECURSOR=1 \
MALLOC_ARENA_MAX=2 HOME=/run/aludra-display XDG_RUNTIME_DIR=/run/aludra-display XDG_CACHE_HOME=/run/aludra-display/cache \
/usr/local/lib/aludra/display/aludra-display
```

- It runs as the user `aludra` with the groups `video`, `render` and `input`, not as root. The
  user has no home directory: what the display writes (Qt's shader cache, screenshots) lies
  in its runtime directory `/run/aludra-display`, in memory, and `HOME` points there too. Only the
  record of aborted widgets (`ALUDRA_ABORTS_FILE`) lies beside it: systemd empties the runtime
  directory when the display crashes.
- The program must not lie under `/run` (mounted without the right to execute). Its cache may.
- The picture is turned by the display itself after `device.rotation` of the state, without a
  restart: it fades to black, turns, arranges itself for the new shape and fades in again. Touch must arrive **unrotated**: before every start
  `aludra-prepare-display` puts a plain udev rule for the touch screen in place
  (`LIBINPUT_CALIBRATION_MATRIX`) and removes any other rule of the frame there (the browser
  surface of the first version turned touch in the driver, and a rule left by it would turn touch
  twice). The same script waits until a screen is connected.
- While the screen rests (night rest, power button) the display switches the panel off itself:
  DPMS of the connector through Qt (`src/screen_power.h`). On the tablet the driver ignores
  `bl_power` of the backlight, and only the display, as DRM master, may set DPMS. It builds with
  the private headers of Qt for that (`qt6-base-private-dev` in `tools/Dockerfile`), the device
  needs no package more.
- The service is expected at `http://127.0.0.1`. If it is not there yet, the display shows the logo
  (`StartView`) and asks again every 4 s. It does not exit.
- Start and end: before the display runs, logo and bar
  stand in the framebuffer (`aludra-boot-logo.service`, and `aludra-prepare-display` before
  every start). The first frame of the display is the same picture in the same pixels
  (`qml/app/start-logo.png`, `start-bar.png`, unscaled, the bar filled by the same rule, the time
  since the kernel started against `ALUDRA_START_EXPECTED_MS`, at most 90 %), so the unit must not
  reset or clear the console. `Main.qml` holds only the window and this start view. Everything else
  (`App.qml`) is compiled and built in the background behind it. Once the first photo is ready the
  bar runs full and the view fades into the slideshow. Once the service has taken a wish to restart
  or switch off, the logo comes back without the bar. `aludra-shutdown-logo.service` keeps it on
  the screen after the display has ended.
- Log: Qt writes to the journal directly, so look there by program
  name: `journalctl _COMM=aludra-displa`. Starts and exits of the unit:
  `journalctl -u aludra-display`.
  If `Main.qml` cannot be loaded the program exits with status 1, and when Qt finds no display
  it aborts. The unit starts it again after 2 s (`Restart=always`).
- On SIGTERM (`systemctl stop`) and SIGINT the program quits its event loop and exits with
  status 0 (`src/stop_signals.cpp`). Without that, `eglfs` would answer both signals itself:
  its console handler (`QFbVtHandler`) restores the keyboard of the console and leaves with
  `_exit(1)`, so every stop was logged as `status=1/FAILURE`. Should the teardown hang (a scene
  graph stuck in the driver), an alarm ends the program 5 s after the signal with status 0 and
  the line `frame.stop: did not end in time` in the journal.

| Variable | Default | Meaning |
|---|---|---|
| `ALUDRA_SERVICE` | `http://127.0.0.1` | address of the service. The only address QML can reach |
| `ALUDRA_PLUGIN_DIRS` | `/usr/local/lib/aludra/plugins:/srv/aludra/plugins` | directories plugins may be loaded from |
| `ALUDRA_QML`, `ALUDRA_FONTS` | `qml` and `fonts` next to the program | where the frame and the fonts lie |
| `ALUDRA_STATS` | `0` | `1`: one line every 5 s with the frames really shown: `fps`. The gaps between them (`avg_ms`, `max_ms`, `p50_ms`, `p95_ms`, `p99_ms`, `over_20ms`, `over_33ms`, and `stutter`: gaps over twice the usual gap of those 5 s, so that a movement stepping at 20 or 10 per second does not count). The work per frame as processor time of the render thread from the synchronisation until the frame is shown (`work_avg_ms`, `work_p95_ms`, `work_max_ms`, `work_over_16ms`) and the rest of that span, the wait for the graphics and the screen (`wait_avg_ms`. The two waits cannot be told apart, and the GUI thread is not counted). `tools/measure_views.py` measures every large view with it on the device (see the file) |
| `ALUDRA_TOKEN_FILE` | `/run/aludra/display-token` | the token that names the display to the service (written by the service, readable by root and the group `aludra`) |
| `ALUDRA_ABORTS_FILE` | none | where the watchdog writes down which display part it is about to abort, for the display that starts after a crash. On the device `/run/aludra-display-aborts/aborts` (the directory is made by `aludra-prepare-display`) |
| `ALUDRA_SIZE` | none | `1280x800`: a window of that size instead of the full screen (checks without a display) |
| `ALUDRA_TURN` | `0` | the turn of the logo that stood on the screen before the start (written by `aludra-prepare-display`). The picture keeps it until the service has answered |
| `ALUDRA_START_EXPECTED_MS` | `20000` | how long a start of the device takes until the first photo, as the last starts took (written by `aludra-prepare-display`). The bar of the start view fills against it |

The line `frame.stats: first frame … ms after the start` is always logged once.
`QML_XHR_ALLOW_FILE_READ` is not set and must not be.

## What QML can reach

- Network: only scheme, host and port of `ALUDRA_SERVICE` (`src/network_guard.cpp`). Redirects
  are not followed. Every request has a time limit of 10 s without an answer, longer where the
  service may work longer: 40 s for a search of a plugin (its data part may run 30 s) and a scan
  of the Wi-Fi, 30 s for the place search, 200 s for a photo and its picture (the converter may
  take 180 s for a photo of the card). The event stream
  (`src/event_stream.cpp`) goes the same way and counts as dead after 60 s of silence (the
  service sends a sign of life every 25 s). It is then opened again every 2 s.
  Every request to the service carries `Authorization: Bearer <token>` from `ALUDRA_TOKEN_FILE`
  (`src/display_token.cpp`): read once, and again after the service answered `401`.
- Files: only the program's `qml` directory, Qt's own modules and `ALUDRA_PLUGIN_DIRS`, after
  resolving links and `..` (`src/file_guard.cpp`).

This keeps a plugin's display part away from the internet and from files. It does not confine
it otherwise: it runs in the display's process and reaches the service as the display does
(`docs/architecture.md`).

- Blocking JavaScript: `src/script_watchdog.cpp` watches the event loop of the window from a
  thread of its own (one wake-up a second). When one pass computes for over 5 s (processor time
  of the window's thread, so that a crowded machine is no loop), it aborts the running
  JavaScript (`QJSEngine::setInterrupted`, Qt 6.8 aborts silently, without an error) and names
  the QML file of the object whose event was being handled (an application-wide event filter
  notes the receiver before every delivery). `PluginCatalog` counts that against the plugin of
  that file. The second time within six hours (`strikeMemoryMs`, an older abort is forgotten)
  the plugin is left out and reported (`POST /api/v2/display`,
  `failed`), and the service names it in `display_failure` from then on. An abort
  can crash Qt itself, so the watchdog first writes down whom it suspects (`src/abort_record.cpp`,
  `ALUDRA_ABORTS_FILE`), and the display that systemd starts after the crash counts that as well:
  the second time the plugin is not even loaded. The record of a plugin is dropped once the
  service has named it. A card that does not
  compile is reported the same way. A loop that starts when the frame hands the part something
  counts against the plugin as well: `PluginSlot` hands over everything the contract names (new
  data, `active`, `controls`, `inRow`, `pageOffset`, `photo`, `context`) and calls `turnPage`
  through `PluginCatalog.runFor`, which names the plugin for that work. And an object inside one
  of the frame's building blocks stands for whoever uses the block: the timer in `Pace` is
  declared in `qml/Frame/`, the handler it sets off in the part (`buildingBlocks`). Not caught:
  work outside JavaScript, and waiting without computing (the service restarts a silent display). Aborted but not counted against a plugin (so no plugin is switched
  off): a loop in a binding of the part that reads the frame's values directly (`Style`,
  `Device`) and runs when those change, one at a step of `Pace` at the rate of the display
  (`stepMs` 0, driven by the window, not by a timer of the block), and one while a card is created
  at the same time as another (each card has been created once alone before that, `placementOf`,
  and that counts). While a part is created, Qt handles events of its own or of the window:
  `PluginSlot` says whose part it is (`PluginCatalog.creating`), and such an event stands for that
  plugin. Of several at a time the large view is meant. This is a suspicion: one of the loops above
  that belongs to another plugin and runs at just that moment is put down to the plugin whose part
  is being created. Tested in C++ (`tests/units/tst_script_watchdog.cpp`):
  a QML test waits from JavaScript, and an abort would end that waiting JavaScript too. What the
  frame makes of an abort and which file is named is `tests/logic/tst_plugins.qml` and
  `tst_plugin_blocking.qml`.

## Checking

```sh
./check display                 # everything below; in a container where Qt 6.8 is missing
display/tools/check.sh --only touch
display/tools/run-test.sh display/tests/logic/tst_touch.qml        # one file, full output
display/tools/run-test.sh --cage display/tests/gpu/tst_shaders.qml
display/tools/compare.sh        # pictures of all views (ALUDRA_REFERENCE=<folder>: next to reference pictures)
display/tools/compare.sh portrait home-stack-sky    # one shape, one view
./check-plugin fuel             # one plugin: description, data part, tests, layout, pictures
```

`check.sh`: baked shaders up to date, no construct that `qmlformat` 6.8 spoils without a word
(`a?.[b]`, `f?.(x)`), no test function that Qt Quick Test would never run (a name ending in
`_data` without a test of the same stem) and no time of day read in the frame past
`Device.now()` (a duration is taken with `Device.elapsedMs()`. All three are in
`tests/static/qml_rules.py`), `qmlformat` without a
message, build without a warning, `qmllint` without a message (after the build, which writes the
description of the types of `Frame.Host`), then the tests, the end of the program on SIGTERM and
SIGINT (`tests/stop_signals.py`), the starts after a crash (`tests/crash_restart.py`) and, last, `copied-plugin-check.sh` (a renamed copy of the
template `plugins/example` has to pass `./check-plugin` without being entered anywhere) and
`warning-check.sh`: the layout check and the pictures fail on any QML warning or error printed
while a view is prepared (`failOnWarning` in `LayoutCase` and `ShotCase`), shown with the
deliberately broken card `tests/plugins/throwing`, which keeps every layout rule and is empty only
because its binding throws.

The test files run side by side (`tools/parallel_tests.py`, as many at a time as the container
has processors, `--jobs <n>` for fewer). Each one is a job with a service of its own
(`tools/isolated.sh`: mock or real service, token file, runtime directory) in a network namespace
of its own, so every job has its service on port 18042 and none meets the state of another. The
container gets the right to make such namespaces (`container.sh --networks`). Where that right is
missing the files run one after the other. The longest of the last run start first
(`build/<machine>/test-times.json`). Compiled files are kept by ccache in the Docker volume
`aludra-display-ccache`: an unchanged source is not compiled again, also in another working
copy. Without the volume (as on GitHub) everything is compiled.

| Where | What | Drawn |
|---|---|---|
| `tests/logic/` | loading plugins (also a broken, a crashing and a refused one), touch and gestures, large view, states (service not there, gone, back, night rest), the event stream, the question about switching off, no work without a change (counted in frames), the guards, the building blocks. The settings: sheet, every page and setting, generated plugin pages for every type of setting, Wi-Fi, questions, errors, the keyboard, the narrow layout at 800 x 1280, and the sheet through a new turn. Portrait (areas, bar, gestures, idle), a new turn while running (all four, touch in each), and the layout of every view of the reference pictures and of every view of every plugin in both shapes (nothing leaves its card or lies on something else, sizes of texts and touch areas) | offscreen, software |
| `../plugins/<id>/tests/` | each plugin's display part: mapping of `data`, words, behaviour | offscreen, software |
| `tests/units/` | what the C++ start program works out without a window (the figures of the measuring aid, the clock for durations, the format of the event stream and the stream against a small server, which local files and which addresses the guards let through, the time limits of requests, in a program of its own: the watchdog for blocking JavaScript) | none |
| `tests/gpu/` | the shaders really draw (rounded pictures, the sphere with its map, light and stand-in, the moon, the soft shadow of captions with its contrast on a white photo) | headless Wayland (cage), software GL |
| `tests/real/` | the display and its settings against the real service in test mode with mock sources | offscreen, software |
| `tests/stop_signals.py` | the real program ends with status 0 on SIGTERM and on SIGINT | offscreen, software |
| `tests/crash_restart.py` | the real program, crashed each time its watchdog aborts a widget (one that never ends when it is handed data, one whose large view is never finished being created): the third start no longer loads that widget, reports it and drops the record | offscreen, software |

The tests run in the display's own test program (`tests/main.cpp`, Qt Quick Test) so that the
guards for network and files are the real ones. `tests/mock_service.py` stands in for the service
(port 18042, with an event stream and a power button to press).
Its example photos are drawn once (`tests/mock_photos.py`, seconds each) and kept in
`display/build/mock-photos/` for every later test job. `parallel_tests.py` draws them before the jobs start.
What a plugin shows comes from the plugin: `plugins/<id>/tests/data/example.json` is an example
of its `data` in the shape of its README, `plugins/<id>/tests/views.json` names its example
settings and the views that are checked and photographed (`tests/mock_views.py`). The mock keeps
one list, the cast of the reference pictures. A plugin outside it joins a scenario by its id.
What the mock answers for the settings (descriptions, searches)
is `tests/mock_settings.py`, for Wi-Fi `tests/mock_wifi.py`. `tests/plugins/every` is a plugin with every type of setting.

`compare.sh` writes to `display/build/compare/`: `shots/<shape>-<view>.png`, `summary.txt` and,
with `ALUDRA_REFERENCE` set to a folder of reference pictures (relative to the project directory),
`sheets/<shape>-<view>.png` (reference | display | difference), for `landscape`
(1280 x 800) and `portrait` (800 x 1280). The views of the plugins are taken as well
(`<shape>-plugin-<id>-<view>.png`, `<shape>-plugin-<id>-settings.png`). They have no reference
picture. `plugin-check.sh <id>` (the display part of `./check-plugin`) takes those of one plugin
into `display/build/plugin-check/<id>/shots/`. In portrait the display departs from the reference
pictures on purpose in some places. The numbers are an aid for the eye: the
reference pictures show the first surface (a web page, deleted since) in Chrome on a Mac, so every
glyph edge differs. The reference pictures are frozen. Nothing generates them any more.

Not checked here, because it needs the tablet: speed, load, memory, start time, `eglfs` on the
real display, real touch and its orientation (the keyboard under real fingers), changing the
Wi-Fi network, the shaders on the Intel driver (the one of `Sphere`, which draws the moon, has not run
there yet: its look and its load are to be measured), and that the line of a chart (`ChartLine`, plain
rectangles instead of a shape of QtQuick.Shapes) is drawn there. The container
renders in software. Its timings mean nothing.
