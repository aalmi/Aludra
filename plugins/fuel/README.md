# Plugin `fuel`: fuel prices around the place of the frame (Germany)

Source: [Tankerkönig](https://creativecommons.tankerkoenig.de), which passes on the prices that
every filling station in Germany has to report to the Markttransparenzstelle für Kraftstoffe
(MTS-K) of the Bundeskartellamt. It needs a free access key that the user enters. One request
every ten minutes (`list.php` with all three fuels) for the place of the frame (`context.place`).

## Terms of the source

Read on 25 November 2026 at <https://creativecommons.tankerkoenig.de> (the section
„Nutzungsbedingungen" and the description of the methods on the same page, there is no separate
document). What they say, and what the plugin does about it:

| Terms | Plugin |
|---|---|
| The data is under CC BY 4.0. The source has to be named, for example with a link to tankerkoenig.de | The large view always shows „Preise: Tankerkönig (MTS-K), CC BY 4.0 · tankerkoenig.de" (`FuelWords.credit`), and the hint of the setting `key` names the source as well |
| Automatic use is allowed and meant: home automation and „smart mirrors" are named, with the rule not to ask more often than once in 5 minutes, and not at round times but with a random delay | `REFRESH_S` = 600 s plus 0 to 120 random seconds per request (`JITTER_S`). The plugin never raises for a failed request and never answers `incomplete`, so the service does not fall into its short retry pauses |
| The free interface is limited to one request a minute | `"min_gap_s": 60` in `plugin.json`: the service never starts the data part sooner after its last start, whatever asks for it (several steps of the radius become one request) |
| For regular prices use `list.php` or `prices.php`, not `detail.php` | only `list.php` is used |
| When the answer says `"ok": false`, show the message and do not go on asking | the message goes to the log of the service, the display shows a sentence, and the next request follows after an hour (`BACKOFF_S`) or when key, place or radius change |
| No mass requests and no mirroring of the stations of whole regions (keys get blocked) | one radius of at most 25 km (the limit of the source) around one place. Only the answer of the last request is kept, and the course of the prices of at most 12 stations for 48 hours on the device |
| Results must not be filtered unless the user asks for it | every station the source lists is shown in the large view (closed ones and ones without the fuel last). The limit to the 50 nearest is said in the settings |
| Keys must not be published. Code examples carry no key | the key is a `secret` setting. Tests use the word `testkey` and a stand-in for the network |
| Oil companies, operators of filling stations and their service providers may not use the interface | concerns the owner of the frame, not the code, see „For the owner" |
| The service comes without a promise of availability | a failed request keeps the last prices for two hours, then says that there are none |

Not covered by the terms and decided here: writing the course of the prices along. It stays on the
device, is cut to 48 hours and to a handful of stations, and is nothing the terms forbid. The
history of all stations is offered by the source separately (CSV, CC BY-NC-SA 4.0) and is not used.

What was tried against the real source (28 November 2026): with the demo key the documentation
names (`00000000-0000-0000-0000-000000000002`, real stations with invented prices) at the place of
its own example request, and with a key it does not know and one in the wrong form. The answers
are in `tests/data/recorded/` and `tests/test_recorded.py` reads them. `ALUDRA_CONTRACT=1` makes the
same test ask the source itself and compare the form. What that showed:

- The list has exactly the documented fields. Both refusals come with HTTP 200 and `ok: false`.
  The one for an unknown key („Key existiert nicht oder ist deaktiviert") did not mention
  „apikey" and was shown as „refused" until then. Every message that mentions a key now counts
  as `key_rejected`, so does HTTP 401 or 403. Every other refusal is `refused`.
- Not seen, because the demo key has no such station: what `list.php` sends for a fuel a station
  does not sell (`prices.php` sends `false`). Everything that is not a number between 0.50 and
  5.00 counts as „no price". A run with a real key of the owner is still to do.

## For the owner

The key is free: <https://onboarding.tankerkoenig.de> (the address the page above names for it).
On 25 November 2026 the page of the source said that no registrations were possible at the moment
because of maintenance work. The key is a line of 36 characters (digits, letters a to f, hyphens).
Enter it under Einstellungen → Widgets → Spritpreise → Zugangsschlüssel. Ask for one key only:
the terms forbid requesting a second one without writing to the operator first.

## Settings

| Key | Type | Values | Meaning |
|---|---|---|---|
| `fuel` | `choice`, display only | `e5` (default), `e10`, `diesel` | the fuel the display shows. `data` always holds all three |
| `radius_km` | `number` | 1 to 25, default 5 | radius around the place, as the crow flies |
| `sort` | `choice`, display only | `price` (default), `distance` | order of the stations |
| `favourite` | `search`, display only | `{"value": "<station id>", "label": "<brand, street, place>"}` or `null` | always on top. Its course of prices is noted from the next fetch on |
| `key` | `secret` | hexadecimal digits and hyphens, up to 36 | access key of Tankerkönig. Never given to a display. `settings.key` in the state is only `true`/`false` |

Context used: `place`, `language` (the name of a station without brand and name in the search,
from `texts/<language>.json`).

`setup` (then `data` is `null`), a key of `messages` in `plugin.json` that the service turns into the
sentence in the language of the frame:

- no key: `key` („Für Spritpreise in den Einstellungen den Zugangsschlüssel eintragen.")
- no place: `place` („Für Spritpreise in den Einstellungen einen Ort wählen.")

Search (`key` = `favourite`): the stations of the last fetch (up to 400, kept in the file
`stations.json` in `files_dir`) whose label holds every word of the query, the nearest first, up to
12 results. An empty query offers the 12 nearest. The search never asks the source. It runs with
every letter typed. Before the first fetch for this place and radius it answers `setup`: `search_loading` („Die
Tankstellen im Umkreis werden noch geladen. Bitte gleich noch einmal suchen.")

## `data`

Prices are euros per litre with three decimals, distances kilometres as the crow flies, times
Unix seconds.

| Field | Type | Meaning |
|---|---|---|
| `place` | object | `lat`, `lon` (numbers): the place the stations were asked for |
| `radius_km` | number | the radius they were asked for |
| `stations` | list, up to 51 | the 50 nearest stations, the nearest first, and the favourite if it lies further away |
| `stations[].id` | string | id of the source (36 characters) |
| `stations[].brand` | string | brand, may be `""` |
| `stations[].name` | string | name, may be `""`. Capitals of the source are turned into ordinary writing |
| `stations[].street` | string | street and house number, may be `""` |
| `stations[].post_code` | string | five digits or `""` |
| `stations[].place` | string | town, may be `""` |
| `stations[].distance_km` | number | distance from `place` |
| `stations[].open` | boolean | open right now |
| `stations[].e5`, `.e10`, `.diesel` | number or `null` | price. `null` if the station does not sell the fuel. At least one is a number |
| `history` | object | station id → list of points, for at most 12 stations: the favourite, the three cheapest open stations of every fuel, and stations followed before |
| `history[<id>][]` | list of 4 | `[time, e5, e10, diesel]`: the prices from that time on. A point is added when a price differs from the point before. At most 96 points, the last 48 hours and the one point before them. A point without any price (`[time, null, null, null]`) is a gap: the prices were not seen for two hours or longer (no successful fetch, the device off), it begins a second after they were last seen |
| `fetched` | integer or `null` | when `stations` was fetched. `null` if there are no prices (never fetched, or older than two hours) |
| `asked` | integer | when the source was last asked, successfully or not |
| `error` | string or `null` | result of the last request: `null` (fine), `key_rejected`, `refused`, `unavailable` |

Example:

```json
{
  "place": {"lat": 52.52, "lon": 13.405},
  "radius_km": 5.0,
  "stations": [
    {
      "id": "00000000-0000-4000-8000-000000000002", "brand": "Spreetank",
      "name": "Spreetank Station", "street": "Musterdamm 3", "post_code": "10178",
      "place": "Berlin", "distance_km": 1.4, "open": true,
      "e5": 1.719, "e10": 1.659, "diesel": 1.569
    }
  ],
  "history": {
    "00000000-0000-4000-8000-000000000002": [
      [1795581000, 1.779, 1.719, 1.629],
      [1795599700, 1.719, 1.659, 1.569]
    ]
  },
  "fetched": 1795599700,
  "asked": 1795599700,
  "error": null
}
```

The largest `data` there can be (51 stations with the longest texts, 12 full histories) stays
below 80 kB. The service allows 256 kB.

## Notes for the display part

- A price is written the way filling stations do: „1,65" with the third decimal raised
  (`FuelPrice.qml`).
- A card offers the favourite and the open stations that sell the chosen fuel: the first one
  large on top with name and distance, the next ones as small tiles below it (two side by side,
  below each other in the narrow card), as many as fit.
- The large view has pages one swipes through sideways. The first answers the one question at a
  glance: „Super E5, am günstigsten“ and the cheapest price of the chosen fuel now, very large,
  with the station and its distance. Beside it the favourite (if set) and the next cheapest as
  tiles. And the course of the last 24 hours. Landscape: number and tiles on the left, the chart
  on the right over the whole height. Portrait: number and tiles side by side on top, the chart
  below over the whole width. The next pages show all stations as tiles in two columns:
  favourite, open ones with the fuel, then the rest, in the order of the setting `sort`. Below
  every page where and when („Berlin · 5 km · Stand 10:04 Uhr“) and the source. After a tap the
  fuels as a segmented control. The pages are drawn with `Pages` of the frame and follow the
  finger (`pageOffset`). Footer and buttons stay where they are, and the band at the bottom
  (`Style.pageDotsBand`) is left to the dots of the pages that the frame draws.
- A tile sets a name too long for one line smaller in two lines and only then cuts it off. The
  distance of a closed station gives way to „geschlossen“ where both do not fit.
- The course is drawn for the favourite, else for the cheapest open station, in steps over the
  last 24 hours up to now: a price holds until the next point. After a gap the course begins
  anew with the next point. No price is drawn over a time nobody saw. A point at the end of the
  window itself belongs to it (the card ends its window at `fetched`, the newest price). Behind the curve a fixed scale of
  colours over the height (green at the lowest price of these 24 hours, yellow, orange, red at
  the highest), which the curve cuts out. The line, the dot and the bubble of now, the words above
  the large price and a stripe on every tile in the colour of their price. A few hours
  below and „Jetzt“ at the right end. The highest and the lowest price named at the line (the
  lowest not when it is the price of now). Now as a glowing dot with the price in a bubble.
  Between two fetches nothing is known, so a change shows up to ten minutes late. After a failed
  fetch the last price is drawn on.
- With `error` set, `stations` holds the last prices while they are younger than two hours.
- Prices are shown for less than two hours after `fetched`, by the clock of the device. The data
  part drops older ones when it runs, but it does not run while the frame has no network: then
  the display part drops them itself (`FuelModel.qml`, at the moment they run out, also while no
  part is in view) and says „Die Spritpreise sind gerade nicht abrufbar.“
  Sentences: `key_rejected` „Der Zugangsschlüssel wird nicht angenommen.", `refused` „Tankerkönig
  nimmt gerade keine Abfragen an.", `unavailable` „Die Spritpreise sind gerade nicht abrufbar.",
  no station at all: „Keine Tankstelle im Umkreis gefunden."
- The course of the prices survives a restart of the service or of the tablet: `fetch` hands it
  to the service as `keep` (`{"history": ..., "seen": <fetched>}`, at most about 40 kB) and takes
  it from `kept` when there is no `previous`. `seen` tells whether the restart was a gap. The service writes it once an hour, so a power cut costs at most the
  last hour of it. The prices themselves are fetched anew.

## Tests

`./check-plugin fuel` runs everything and takes pictures of the views of `tests/views.json`. Singly:
`./check unit --only plugins/fuel` and `display/tools/run-test.sh plugins/fuel/tests/tst_fuel.qml`.
The other answers in `tests/data/` are invented after the documented shape of the source (a key
of the owner was not used). No test needs the internet.
