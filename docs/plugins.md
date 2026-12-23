# Writing a plugin

Everything the frame shows beside the photos is a plugin: a folder with a description, a data part
(Python), a display part (QML), texts and tests. The shipped widgets use the same interface as your
own, there is no shortcut for built-in ones. A plugin is written without changing a file outside its
folder. The service, the display, the settings pages and `./check` find it on their own. How plugins
run on the device is in [architecture.md](architecture.md).

![The large view of the weather plugin](images/weather.webp)

## Start from the example

You need Python 3.9 or newer and `git`. Everything that draws needs Qt 6.8 or Docker. No tablet is
needed.

```sh
cp -R plugins/example plugins/tides
```

The name is lower case letters, digits and underscores. Then, in `plugins/tides/`:

1. In `plugin.json` set `id` to `tides`, change `name`, `summary` and `icon`, and delete `"shipped":
   false`. That line only keeps the template off the device.
2. Rename `Example*.qml` to `Tides*.qml` and `tests/tst_example.qml` to `tests/tst_tides.qml`. In
   the `.qml` and `.py` files replace the type names `Example...` with `Tides...` and
   `plugins.example` with `plugins.tides`.
3. Run `./check-plugin tides` and look at the pictures it writes.

```
plugins/tides/
├── plugin.json        description: name, settings, interval, allowed hosts
├── source.py          data part: fetch(request) gets or calculates `data` (optional)
├── Card.qml           the small card in the bar
├── Detail.qml         the large view after a tap (optional, then "detail": true)
├── TidesLook.qml      design values of this plugin only
├── TidesWords.qml     names the visible texts and builds sentences with values
├── TidesModel.qml     turns `data` and settings into what is shown
├── texts/<lang>.json  the visible texts, one file per language
├── assets/, shaders/  own pictures and shaders
├── README.md          the source and its terms, settings, shape of `data`
└── tests/             test_*.py, tst_*.qml, data/example.json, views.json, request.json
```

## plugin.json

The service checks the description in `service/frame_service/plugins/manifest.py`, its settings in
`setting_specs.py` next to it. A plugin whose description does not hold up is not loaded, and the
settings show the reason.

| Field | Meaning |
|---|---|
| `id` | `[a-z][a-z0-9_]{1,30}`, equal to the folder name |
| `api`, `version` | `1`, the version of the plugin interface, and the version of the plugin (`1.0.0`) |
| `name`, `summary`, `notice` | name, one sentence about it, and an optional condition of use shown with its switch. Each an object of texts per language |
| `icon` | `{"path": ..., "color": "#rrggbb"}`, a line drawing on 24 × 24 as an SVG path |
| `interval_s` | seconds between fetches, 60 to one year, only with `source.py`. Without it `fetch` runs at the start, when its inputs change and when it asks with `next_s` |
| `live_interval_s`, `min_gap_s` | optional. The interval while the large view is open on the device (at least 10, below `interval_s`, needs `"detail": true`), and the least gap between two fetches, whatever asks for them |
| `network` | hosts the data part may ask: `api.example.org`, `*.example.org`, `*-api.example.org`. Empty means no network, except for the addresses the user enters in a `url` field with `network`. A plugin with hosts of either kind waits while the device is offline. With `"network_optional": true` its data part is called then as well |
| `uses` | what the plugin gets from the frame: `place`, `country`, `language`, `night`, and what the user can allow per plugin: `photos`, `current_photo`, `attention`, `slideshow` |
| `settings` | up to 40 settings. Both settings pages are generated from them |
| `messages` | sentences the data part names by key when a setting is missing: `{"place": {"en": "..."}}` |
| `credits` | where the data come from: `what` (texts), `source`, `licence`, `url` (https). Needed as soon as `network` names a host |
| `licenses` | like `credits` plus `file`: origin and licence of pictures and data the plugin brings along |
| `regions`, `area` | countries (`["DE"]`) and a rectangle `[south, west, north, east]` in degrees where the plugin is useful. Elsewhere it is listed further down in the settings and cannot be switched on. When the user changes country or place, the frame switches it off and back on once it fits again. Without a known place only `regions` count |
| `category`, `content_languages`, `coverage`, `source_countries` | optional, for the list of widgets in the settings. `category` is the group the plugin is listed in among those that run everywhere: `time_weather`, `news_money`, `home` or `other` (also without it). `content_languages` names up to 12 languages of the content (ISO 639-1, `["de", "ar"]`) when it does not follow the language of the frame. `coverage` is a short restriction, an object of texts per language of at most 60 characters each, `de` required (`{"de": "Nur US-Börsen", "en": "US exchanges only"}`). `source_countries` names the countries (ISO 3166, as under `regions`) a plugin without `regions` has sources of its own for. No code may occur twice |
| `reveals` | keys of `secret` settings the plugin makes visible (a QR code of a password). Its data then never leave the device |
| `detail`, `shipped` | `"detail": true` if there is a `Detail.qml`. `"shipped": false` keeps a template out of the image |

A setting has `key`, `type`, `label` and optionally `hint`, `default` and `display_only`. The types
are `text`, `number` (`min`, `max`), `switch`, `choice` (`options`), `place`, `search`, `secret`,
`date` (`"year": false` for a day without a year) and `list` (`fields`, `max`, `item`). `text`,
`secret` and `search` take a `pattern`, a small and bounded part of regular expressions. A `search`
with `"browse": true` asks `search()` with an empty query as soon as its page opens and shows the
suggestions. Any hit may carry a short second line, `note`. A chosen hit is shown by its `label`.
With `"show_value": true` its value stands below it, for a value that means something to the user
(a ticker symbol). Mark every setting that only changes how things look as `"display_only": true`.
Otherwise each tap on it costs a request to the source.

A field of a `list` may also be a `url`: an address the user gives the plugin, such as a feed of
their own. The service takes only `https` with a name on the internet and port 443, and stores it
in a fixed form (`https://` added where it is missing). With `"network": true` on the field the
data part may reach the hosts of the stored addresses, on port 443 and nowhere else, even though
`network` does not list them. Whatever such a name leads to is checked at every connection: an
address of this device or of the home network is refused, and the connection goes to the very
address that was checked, so a name that answers differently the second time gets nowhere. With
`"check": true` on the list a new or changed entry is checked before it is stored: the service
calls `check(request)` of the data part with `request["key"]` and `request["entry"]`, and the data
part may then reach only the hosts of that entry. Return `{"entry": {...}}` (the entry, completed
where you like, with every address unchanged) or `{"refused": "<key>"}` with a key of `messages`.
Such an address field has no `default`, and a list whose fields open hosts has no default entries:
only the user opens a host. With `"secret": true` on the field the address is a secret, such as the
private address of a calendar: the data part gets it, the surfaces and the display part only see a
placeholder, and `item` must not name the field. Never put it into `data` or the log. The same
address twice in one list is refused. A `choice` field of a
list with `"follows_language": true` starts a new entry at the language of the frame where that is
one of its options.

## source.py

```python
from frame_kit import net


def fetch(request: dict) -> dict:
    place = request["context"].get("place")  # only what `uses` names
    if place is None:
        return {"setup": "place"}  # a key of `messages`
    answer = net.get_json("https://api.example.org/v1/tides", limit_bytes=500_000)
    return {"data": {"high": checked(answer)}}
```

The service calls `fetch` in a process of its own: every `interval_s`, right after a changed
setting, and with growing pauses after a failure. A data part has no loop, no thread and no cache.
Retries, the last good state and the log belong to the service.

- `request` carries `settings` (secrets in plain text), `context`, `previous` (the last `data` or
  `None`), `kept`, `changed`, `online`, `live`, `allowed`, `plugin_dir` and `files_dir`.
- Return `{"data": {...}}` (at most 256 kB), `{"setup": "<key>"}` when a setting is missing, or
  raise. After an exception the last state stays on screen as stale and the service tries again.
- Beside `data` you may return `next_s` (when to fetch next), `incomplete` (ask again soon), `keep`
  (up to 64 kB that survive restarts), `suggest` (photos for the slideshow) and `links` (up to 50
  https links to what the widget shows, `{"title", "source", "url", "language", "time", "until"}`,
  listed on the phone page under the widget).
- Check everything from outside before it goes into `data`: type, range and length of every field.
  `previous` and `kept` come back unchecked as well.
- `data` holds identifiers, not words. Send `"kind": "paper"` and let the display translate it.
  Times are Unix seconds, names English `snake_case`, missing values `null`.
- Files (pictures) go into `request["files_dir"]` (16 MB, 8 MB per file) and `data` points to them
  with `"file:<name>"`. The display never loads anything from the internet.

The kit `frame_kit` (`service/frame_service/kit/frame_kit`) is the one package beside the standard
library. `net.get_json` and `net.get_bytes` ask over `https` only, with a time and size limit, and
follow no redirect to a host that is not listed. Every failure is a `net.FetchError`. `inputs`
checks the place and the age of what was fetched, `astro` calculates sun and moon, `qr` makes a QR
code.

Time limits: a request takes 15 s at most by default (`timeout_s`), and the service ends the whole
run after 30 s and keeps nothing of it. A data part that asks two sources gives each less
(`timeout_s=12`). A run may use 256 MB of memory.

## The display part

`Card.qml` has the root `Card`, `Detail.qml` the root `Item`. The frame sets their properties:
`content` (`data` or `null`), `settings`, `context`, `status`, `message`, `active`, `session` and
`files`. The large view also gets `controls`. Import only `QtQuick` and `Frame`.

- Shared values come from `Style`: colours, fonts such as `Style.fontCardLabel`, paddings,
  durations. Every number and colour that is only this plugin's own goes in `<Name>Look.qml`, as in
  `plugins/example/ExampleLook.qml`. No number goes in `Card.qml`.
- `<Name>Model.qml` checks `content` field by field. A missing field gives an empty value, not an
  error.
- A secret setting is only `true` or `false` in the display. While `active` is false nothing runs.
- Buttons of a large view sit inside `Revealed { shown: root.controls }`. A view never changes a
  setting itself, it asks the frame with `signal settingsChangeRequested(changes)`.
- Touch goes through `TouchArea`, never `MouseArea`. Use the building blocks of `Frame` (`Label`,
  `RowList`, `PillButton`, `ChartLine`, `Pages`, `Sphere`, `Credit`) before you draw something
  yourself.

The layout check enforces three rules at every size a card can get, roughly 130 to 500 wide and 120
to 510 high: no text smaller than 10, no touch area smaller than 44 in either direction, and no text
that leaves its card or lies on another.

![The large view of the news plugin](images/news.webp)

## Texts, tests and the check

Visible texts live in `texts/<lang>.json` and are read through `<Name>Words.qml`, never written in
the code. A sentence with a value is one whole sentence with placeholders (`"Next high tide
{time}"`), a counted word has plural forms. `Texts` formats dates, times and numbers. Position
things with `anchors`, not `x`, so that Arabic can mirror the layout. What means a direction (a
clock face, a time axis, a globe) turns mirroring off for itself. `./check` wants every text in
every language of the frame, see [translations.md](translations.md).

Data part tests are `tests/test_*.py` with `SourceCase` from `tests.lib.plugin_testing`. It stops
the clock and answers every request from `self.network.answers`, so no test reaches the internet.
Display tests are `tests/tst_*.qml` with `PluginTestCase`. `tests/views.json` names the states the
layout check looks at. `plugins/example/tests/` shows all three.

```sh
./check-plugin tides              # everything. --no-display leaves out what needs Qt
./check-plugin tides --online     # the data part may ask its real source
```

The command checks the description, runs `fetch` once in the real starter of the service, runs the
tests, lints the QML and checks the layout of every view in landscape and portrait. Pictures of
every view land in `display/build/plugin-check/tides/shots/`.

## Foreign sources

Settle this before the first line of code and write it into the `README.md` of the plugin.

- The terms of the source must allow automated queries. If they do not, the plugin is not built.
  Note the date and where you read them, and choose `interval_s` and `min_gap_s` by what they allow.
  The sources of the shipped plugins are listed in [data-sources.md](data-sources.md).
- Every query identifies itself as `Aludra/<version> (+<project address>)`, honestly as this program
  and never as a browser. The user agent is set in one place (`frame_kit.identity`) and a plugin
  cannot change it.
- A source without clear terms needs a `notice` in `plugin.json`. The settings show it with the
  switch before the user turns the plugin on.
- Name every source under `credits`. If it asks to be named beside the data, name it in the large
  view too.
- A key is a `secret` setting the user enters. No key in code, tests, examples or the log. Tests and
  the build never ask the real source.

![The large view of the sky plugin with sun and moon](images/sky.webp)

## Common mistakes

- `a?.[b]` and `f?.(x)` in QML. `qmlformat` 6.8 drops the `?.` silently. Write `table ? table[key] :
  undefined`.
- Comparing right after a change. `RowList`, `Row` and `Column` arrange one step later, so a test
  waits.
- A sentence glued from pieces (`count + " days"`). It cannot be translated.
- A word that breaks out of a narrow card. Give single lines `elide` and a width, sentences
  `wrapMode`.
- A host missing under `network`. The log then says `tried to reach undeclared host`.
- The wall clock in tests or for durations. Use `Tick` or `Device.now()` for now and
  `Device.elapsedMs()` for how long something takes.

## Onto the device

A plugin of your own lives on the data area under `/srv/aludra/plugins/<id>/` and survives updates.
Copying it needs an image you built yourself with your SSH key (`build/authorized_keys`, see
[getting-started.md](getting-started.md)). The public image has no SSH, so only the shipped plugins
run there. How to replace it with a build of your own is in [own-software.md](own-software.md).

```sh
ssh root@aludra.local 'mount -o remount,rw /'
rsync -a --delete --exclude tests --exclude __pycache__ --exclude '*.frag' \
  plugins/tides/ root@aludra.local:/srv/aludra/plugins/tides/
ssh root@aludra.local 'mount -o remount,ro /; systemctl restart aludra'
```

Then turn it on under Settings, Widgets. `journalctl -u aludra -b` shows what the data part reports.
Installing a plugin from someone else means trusting its author: the data part is confined, the
display part runs inside the display program.

## Checklist

- [ ] `./check-plugin <id>` and `./check` pass, and you looked at the pictures in both orientations
- [ ] no file outside `plugins/<id>/` changed, no keys, addresses or places of your own anywhere in
  it
- [ ] `README.md` names the source, its terms with a date, the settings and the shape of `data`
- [ ] the terms allow the queries, the intervals are kept, the source is under `credits`
- [ ] every host under `network`, every setting that only changes the look is `display_only`
- [ ] tests for the good case, the failure and the limits in both parts
- [ ] no number outside `<Name>Look.qml`, no text outside `texts/` and `messages`, nothing runs
  while `active` is false
- [ ] pictures and data you bring along are under `licenses`
