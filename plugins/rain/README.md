# Plugin `rain`: the rain of the next hour at the place of the frame

Does it rain within the next 60 minutes, when does it begin and end, and how strong does it get?
For the place of the frame (`context.place`), from two sources that the data part chooses between
by itself:

- **Radar:** the precipitation radar of the Deutscher Wetterdienst (product RV: measured, and
  extrapolated for two hours, in steps of 5 minutes on a grid of 1 km), read through
  [Bright Sky](https://brightsky.dev). For places a radar of the DWD sees: Germany and a strip
  beyond its borders.
- **Weather model:** [Open-Meteo](https://open-meteo.com), precipitation in steps of 15 minutes.
  Coarser, a forecast instead of a measurement. For every other place, and whenever the radar
  gives nothing usable. `data` says which of the two it holds (`source`).

No key, no registration.

## Terms of the sources

Read on 26 November 2026 at the addresses named.

### Bright Sky and the Deutscher Wetterdienst

- <https://brightsky.dev/> and the description of the interface, <https://brightsky.dev/docs/>
  (generated from <https://api.brightsky.dev/openapi.json>, which was read as text)
- <https://www.dwd.de/DE/service/rechtliche_hinweise/rechtliche_hinweise_node.html>
  („Rechtliche Hinweise") and the page it links to for the wording of the credit,
  <https://www.dwd.de/DE/service/rechtliche_hinweise/vorlagen_quellenangabe.html>. Both pages
  were read through a tool that returns excerpts. The quotes from them are as it gave them.

| Terms | Plugin |
|---|---|
| Bright Sky: „The public instance at `https://api.brightsky.dev/` is free-to-use for all purposes, **no API key required**!" | one request every 5 minutes, every 10 while the hour is dry. No key |
| Bright Sky names no limit of requests. It asks to keep answers small: „That's quite a lot of data, so use `lat`/`lon` or `bbox` whenever you can", and for the format `plain`: „If you have a small-ish bounding box (e.g. 250 x 250 pixels), using the `plain` format should be fine." | every request names the place and `distance=1000`, which is 3 × 3 pixels and 12 frames: about 300 bytes on the wire. `interval_s` 300 because the radar is renewed every 5 minutes, `min_gap_s` 120 so that nothing (a retry after a failure, a place changed several times) asks more often than every 2 minutes |
| Bright Sky: „Please note that the DWD's Terms of Use apply to all data you retrieve through the API." | see the next rows |
| DWD: freely accessible geodata „dürfen unter den Bedingungen der Lizenz Creative Commons BY 4.0 (CC BY 4.0)" be used further, „unter Beigabe eines Quellenvermerks" | `credits` in `plugin.json` (shown under „Lizenzen und Quellen") and the credit of the large view |
| DWD: the credit stands directly next to the information used. Unchanged data: „Quelle: Deutscher Wetterdienst". Changed or edited data get a note of the change, for example „Datenbasis: Deutscher Wetterdienst, Einzelwerte gemittelt" | the plugin evaluates the values (the largest of nine pixels, a rate, begin and end), so the large view always shows „Datenbasis: Deutscher Wetterdienst (CC BY 4.0), Radarwerte ausgewertet · über Bright Sky" (`RainWords.creditRadar`), and a test makes sure the line is never cut off. The small card names no source (no card has a footer). The large view is one tap away |
| Bright Sky promises no availability („I try to keep it alive, fast, and free-of-charge") | when the radar gives no usable answer, the weather model is asked instead |

### Open-Meteo

<https://open-meteo.com/en/terms>, <https://open-meteo.com/en/licence> and the section on
15-minutely data of <https://open-meteo.com/en/docs> (the same source as the plugin `weather`,
the whole review is `docs/data-sources.md`).

| Terms | Plugin |
|---|---|
| „You may only use the free API services for non-commercial purposes." „Personal home automation purposes" are named as non-commercial | concerns the owner of the frame: selling devices with the image is commercial use and needs a contract with Open-Meteo |
| „Less than 10'000 API calls per day, 5'000 per hour and 600 per minute." | at most one request every 5 minutes (288 a day), and only where the radar is not used |
| „API data are offered under Attribution 4.0 International (CC BY 4.0)." And: „You must include a link next to any location Open-Meteo data are displayed" | the large view then shows „Wetterdaten: Open-Meteo.com (CC BY 4.0)" (`RainWords.creditModel`). The tablet has no browser, so the address stands as text |
| 15-minutely data: „Only available in Central Europe and North America. Other regions use interpolated hourly data." | elsewhere the four bars are hourly values spread over the hour, and the large view always says that the values come from a weather model, not from the radar |

## What was tried against the real sources

On 26 November 2026, for Berlin (52.52, 13.405), with the name the frame gives itself
(`Aludra/2026.11.0`) and `Accept-Encoding: gzip`, which `frame_kit.net` sends by itself:

- one request to `/radar` with `format=plain`, `distance=1000`, `date` and `last_date`: HTTP 200,
  gzip, 302 bytes (2 kB unpacked), a grid of 3 × 3 whole numbers per frame. The answer is
  `tests/data/radar.json`. The question the draft left open is settled with it: `plain` is
  refused only without a packed answer, and the kit asks for one, so nothing has to be unpacked
  by the plugin, and the byte order of the format `compressed` does not matter.
- one request to Open-Meteo with `minutely_15=precipitation`: the answer is
  `tests/data/forecast.json`.
- `./check-plugin rain --online` once: the data part in the real starter of the service.

It was a dry night: **an answer of either source with rain in it has not been seen.** The
answers with rain in the tests are written after the recorded ones. Also not seen: what Bright
Sky answers for a place outside its grid (the plugin never asks for one) and a pixel without
data (the format of the DWD marks it with a value above 4095, such values are left out).

## How the data part reads the sources

- **Coverage** (`coverage.py`): the grid of the radar product is far larger than what the radars
  see, and Bright Sky warns: „The DWD data does not cover the whole grid! Many areas near the
  edges will always be `0`." An answer cannot tell a dry pixel from one nobody measures. The
  radar is therefore asked only for places within 130 km of one of the 17 radars of the DWD
  (sites from „Metadaten zu den Radaren des Radarverbunds des DWD", as of 25 April 2018). The
  130 km are chosen here, with a margin. The range the DWD uses was not looked up.
- **Radar** (`bright_sky.py`): asked for the twelve frames from the five minutes of now on. A
  frame is named by the end of its five minutes. A pixel holds hundredths of a millimetre in
  five minutes, so `mm/h = value × 0.12` („Dateiformat des RV-Produkts", version 1.01, section
  2.2). Of the nine pixels the largest counts: the frames are extrapolated, and a shower a
  kilometre away is within what such a forecast is wrong by. The forecast is used only if all
  twelve frames are there, every one is a forecast (a measured frame in the future means the
  clock of the device is behind) and the measurement they start from is at most 20 minutes old.
- **Weather model** (`open_meteo.py`): the four values after now. A value is the sum of the
  15 minutes before its time („Preceding 15 minutes sum"), so `mm/h = value × 4`.
- **Spells** (`spells.py`): a bar counts as rain from 0.1 mm/h on. Bars of rain next to each other
  are one spell. A single dry frame of the radar (less than 10 minutes) does not end it.
- Radar does not tell rain from snow, so the plugin always says „Regen".

## Settings

| Key | Type | Values | Meaning |
|---|---|---|---|
| `only_rain` | `switch`, display only | default `true` | the card is left out (`empty`) while no rain is expected within the hour |
| `alert_min` | `choice`, display only | `"5"`, `"10"`, `"15"` (default), `"30"`, `"60"` | the card reports itself (`urgent`) when rain begins within this many minutes |

Context used: `place`. Permission used: `attention` (the card may report itself, the user can
switch it off on the settings page of the plugin).

`setup` (then `data` is `null`): no place. `place`, the key of the sentence under `messages` in
`plugin.json` („Für das Regenradar in den Einstellungen einen Ort wählen.“).

A failed fetch (both sources down, an unusable answer of the weather model) raises: the service
keeps the last `data` as `stale` and tries again with growing pauses, never sooner than
`min_gap_s`. The display hides a forecast that was fetched more than 20 minutes ago.

## `data`

Times are Unix seconds, rates millimetres an hour.

| Field | Type | Meaning |
|---|---|---|
| `place` | object | `lat`, `lon` (numbers): the place the forecast is for |
| `source` | string | `dwd_radar` (radar, through Bright Sky) or `open_meteo` (weather model, the coarser source) |
| `step_min` | integer | length of a bar in minutes: 5 (radar) or 15 (weather model) |
| `measured` | integer or `null` | radar: the measurement the forecast starts from. `null` for the weather model |
| `bars` | list of 12 (radar) or 4 (weather model) | the hour from the step that holds the moment of the fetch on, without gaps |
| `bars[].time` | integer | begin of the step |
| `bars[].mm_h` | number | mean rate of precipitation in the step, two decimals |
| `spells` | list, up to 6 | the spells of rain within the bars, the first one first. `[]` for a dry hour |
| `spells[].starts` | integer | begin of the first bar of the spell. Not later than `fetched` when it is raining already |
| `spells[].ends` | integer or `null` | end of the last bar of the spell. `null` when it still rains as the hour ends |
| `spells[].peak_mm_h` | number | the strongest rate within the spell |
| `fetched` | integer | when the source was asked |

Example (`tests/data/example.json`, shortened): rain from 10:20 to 10:50, asked at 10:09.

```json
{
  "place": {"lat": 52.52, "lon": 13.405},
  "source": "dwd_radar",
  "step_min": 5,
  "measured": 1782288000,
  "bars": [
    {"time": 1782288300, "mm_h": 0.0},
    {"time": 1782289200, "mm_h": 0.6},
    {"time": 1782289500, "mm_h": 1.8}
  ],
  "spells": [
    {"starts": 1782289200, "ends": 1782291000, "peak_mm_h": 2.4}
  ],
  "fetched": 1782288540
}
```

With rain ahead the data part is called again after `interval_s` (5 minutes). A dry hour names
`next_s` 600. It keeps nothing across restarts and writes no files.

## Notes for the display part

- `data` names moments. The display says what they mean now. The sentence follows the first
  spell that is not over: „Regen in 12 Minuten" (it begins later), „Regen hört in 25 Minuten auf"
  (it has begun and ends within the hour), „Regen hält die nächste Stunde an" (it has begun and
  `ends` is `null`), „Trocken in der nächsten Stunde" (no spell left). Minutes are rounded up.
- Strength in words by the strongest rate of the spell: below 2.5 mm/h „Leichter Regen", below
  10 mm/h „Mäßiger Regen", from there on „Starker Regen".
- Bars: one per step that is not over. Their height follows the square root of the rate and is
  full at 10 mm/h, so that light rain stays visible beside heavy rain. A dry step keeps a stub.
  A dry hour is drawn in the quiet colour. The large view lays two quiet lines across the bars,
  named „mäßig" (2.5 mm/h, half the height) and „stark" (10 mm/h, the full height), and names
  every quarter of an hour below them. The card names the begin and the end.
- The card is `empty` with `only_rain` while no spell is left, and `urgent` while the next spell
  begins within `alert_min` minutes. Rain that is already falling does not report itself.
- A card that is out of view has no running clock. Its model then counts from `fetched`, which
  the service renews every 5 to 10 minutes. That is what `empty` and `urgent` follow while the
  card is not showing.
- More than 20 minutes after `fetched` (no network) the forecast is not shown any more: the card
  is left out or says „Gerade gibt es keine aktuelle Regenvorhersage.", the large view says the
  same.
- „Stand" in the large view is `measured` for the radar and `fetched` for the weather model.

## Tests

`./check-plugin rain` runs everything and takes pictures of the views of `tests/views.json`.
Singly: `./check unit --only plugins/rain` and
`display/tools/run-test.sh plugins/rain/tests/tst_rain.qml`. `tests/data/radar.json` and
`tests/data/forecast.json` are recorded answers of the sources (see above), the other files in
`tests/data/` are example `data` for the views. No test needs the internet.
