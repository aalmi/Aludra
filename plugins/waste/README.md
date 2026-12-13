# Plugin `waste`: waste collection dates (Germany)

Source: the "Abfall-Navi" of regioIT, which several German districts and towns use for their
waste calendar (`https://<provider>-abfallapp.regioit.de/abfall-app-<provider>/rest`). Dates are
fetched twice a day. `"regions": ["DE"]`: the plugin is only offered in Germany.

Not supported: calendars that need a house number in addition to the street.

## Settings

| Key | Type | Values | Meaning |
|---|---|---|---|
| `provider` | `text` | lower-case letters, digits, `-` | id of the calendar: the first part of the host name of its Abfall-Navi |
| `town` | `search` | `{"value": "<id>", "label": "<name>"}` or `null` | town within the calendar |
| `street` | `search` | `{"value": "<id>", "label": "<name>"}` or `null` | street within the town |

Context used: none.

`setup` (then `data` is `null`), the key of the sentence under `messages` in `plugin.json`, also
the answer of the search:

- `provider`, no `provider`: „In den Einstellungen den Abfallkalender wählen.“
- `town`, no `town`: „In den Einstellungen den Ort wählen.“
- `street`, no `street`, or one that is not a street of the chosen town (the town was changed and
  the street kept): „In den Einstellungen die Straße wählen.“

Search: `key` = `town` lists the towns of the provider, `key` = `street` the streets of the chosen
town. Names beginning with the query first, then names containing it, up to 12 results. The lists
of towns and streets are kept in `files_dir` for 24 hours so that typing does not fetch them again
and again. A fetch checks the street against the same list of streets.

## `data`

| Field | Type | Meaning |
|---|---|---|
| `street` | object | `value`, `label`: the street the dates were fetched for |
| `collections` | list, up to 60 | collection days from the day of the fetch on, ascending |
| `collections[].date` | string | calendar day, `YYYY-MM-DD` |
| `collections[].kinds` | list | what is collected that day, without duplicates |
| `collections[].kinds[].name` | string or `null` | name of the kind of waste as the source writes it (a trailing rhythm such as „2 wö.“ removed). `null` when the source does not name it |
| `collections[].kinds[].color` | string | `#RRGGBB` from the source, `#8E8E93` when it gives none |
| `fetched` | integer | when the dates were fetched, Unix seconds |

Example:

```json
{
  "street": {"value": "1234567", "label": "Musterstraße"},
  "collections": [
    {"date": "2026-11-26", "kinds": [{"name": "Restmüll", "color": "#5A5A5A"}]},
    {"date": "2026-12-01", "kinds": [{"name": "Papier", "color": "#0A64C8"},
                                     {"name": "Bioabfall", "color": "#7A4A1E"}]}
  ],
  "fetched": 1795599700
}
```

## Notes for the display part

- `collections` may contain days that have passed since the fetch (it is refreshed twice a day):
  show only entries with `date` on or after today. When none is left, or `collections` is empty,
  card and large view say „Keine Termine bekannt.“ below their title. „Die Termine werden
  geladen …“ only while no `data` has come.
- „Heute“, „Morgen“, weekday and month names are texts of the display. A kind without a name is
  shown as „Abholung“.

## Tests

`./check unit --only plugins/waste`: the answers in `tests/data/` are
invented after the shape of the source (a real calendar would name a real place).
