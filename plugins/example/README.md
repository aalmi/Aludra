# Plugin `example`: the days until a day of the year

The smallest complete plugin: a data part that only calculates, a small card, a large view, one
setting of every common kind (a list of entries with a date among them), tests for both parts. It
is the template of `docs/plugins.md`: copy the folder, rename it, replace what it does. It is checked like
every plugin (`./check`, `./check-plugin example`) but does not go onto the device
(`"shipped": false` in `plugin.json`, remove that line in your copy).

## Source and its terms

None: the plugin asks nobody. It calculates from the date of the device and a small table of
days (`days.py`). Easter Sunday by the method of Butcher and Meeus. A plugin with a source says
here where its data comes from, what the terms of the source allow (with the date they were
read), how often it asks, and what was and was not tried against the real source, see
`plugins/fuel/README.md` for a full example.

## Settings

| Key | Type | Values | Meaning |
|---|---|---|---|
| `day` | `search` | `{"value": "<id of a day>", "label": "<name>"}` or `null` | the day that is counted to. Without one the plugin answers `setup` |
| `own` | `list` (up to 5) of `name` (`text`, 1 to 24 characters) and `date` (`date` without year, `"MM-DD"`) | `[{"name": "Omas Geburtstag", "date": "08-15"}]`, default `[]` | days of the user that return every year. They join the days to come |
| `title` | `text`, display only | up to 24 characters, default `""` | heading of the card and of the large view. Empty: „Noch" and „Bis dahin" |
| `rows` | `number` | 1 to 8, default 5 | how many days to come `data` lists |
| `weekday` | `switch`, display only | default `true` | whether dates show the weekday |
| `unit` | `choice`, display only | `days` (default), `weeks` | what the display counts in. `data` always holds days |

Context used: `language` (names of the days from `texts/<language>.json`, English where a name is
missing, else German).

`setup` (then `data` is `null`): no day chosen. `day`, the key of the sentence under `messages` in
`plugin.json` („Für den Countdown in den Einstellungen einen Tag wählen.“).

Search (`key` = `day`): the days of `days.py` whose name holds every word of the query, by name.
An empty query offers all eight. The search asks nobody.

## `data`

| Field | Type | Meaning |
|---|---|---|
| `today` | string | the date of the device, `YYYY-MM-DD` (local time) |
| `day_of_year` | integer | 1 for 1 January |
| `days_in_year` | integer | 365 or 366 |
| `chosen` | object | the chosen day: `id`, `name` (in the language of the frame), `date` (`YYYY-MM-DD`, the next time it comes, today counts), `days` (0 on the day itself) |
| `upcoming` | list, up to 8 | the days to come in the same form, the nearest first, as many as `rows` says. The days of the user are among them with the `id` `own_<place in the list>`. 29 February comes in its next leap year |
| `computed` | integer | when this was calculated, Unix seconds |

Example: `tests/data/example.json`.

The data part asks to be called again a few seconds after the next midnight (`next_s`), but an
hour later at the latest: the service counts the pause on a clock that knows nothing of the date,
so after the date of the device is corrected a pause until "midnight" would end at the wrong time. It keeps nothing across restarts (`keep`) and writes no files.

## Notes for the display part

- The texts stand in `texts/<language>.json`, German (`de.json`) is the source and complete, a
  language may leave texts out (they are shown in English, else German). `ExampleWords.qml` names
  each text and builds the sentences with values (`"bis {name}"`, `{"one": "{count} Tag",
  "other": "{count} Tage"}`). The names of the days (`dayNames`) are read by the data part
  (`days.py`) for `data` and the search.
- In a language written from right to left the frame mirrors the view: the rows of the large view
  are anchored, so names stand right and the count left.
- Weeks are whole weeks. Less than a week is shown in days, the day itself as „Heute".
- A narrow card (the bar of the portrait layout) sets the number smaller and leaves the date out.
- The large view offers „Tage" and „Wochen" behind the controls. Choosing one asks the frame to
  change the setting `unit` (`settingsChangeRequested`).

## Tests

`./check-plugin example` runs everything and takes pictures. Singly:
`./check unit --only plugins/example` and
`display/tools/run-test.sh plugins/example/tests/tst_example.qml`. `tests/views.json` lists the
views that are checked and photographed, `tests/data/` holds their example `data`,
`tests/request.json` the request the data part is tried with in the starter of the service.
