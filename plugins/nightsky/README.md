# Night sky (`nightsky`): aurora and shooting stars

A card that is missing on most days of the year. It is only there when the coming night promises something at the
place of the frame: a major meteor shower near its peak under a dark sky, or an aurora. Then it appears from the
afternoon before, and it calls for attention once, shortly before the time comes.

**False alarm is the main risk.** A card that calls people outside three times for nothing gets switched off. All
thresholds below are therefore chosen cautiously: better to announce once too rarely.

## Sources and their terms

All addresses fetched on **26 November 2026**. A technical review, not legal advice.

### Kp forecast: NOAA Space Weather Prediction Center

- Address: `https://services.swpc.noaa.gov/products/noaa-planetary-k-index-forecast.json`, no key.
- Answer (recorded in `tests/data/kp.json`): a list of 81 objects three hours apart, seven days back and three
  ahead, times in UTC without a marker. 6909 bytes, `cache-control: max-age=60`.

  ```json
  {"time_tag": "2026-11-26T21:00:00", "kp": 5.0, "observed": "estimated", "noaa_scale": "G1"}
  ```

  `observed` is `observed`, `estimated` or `predicted`. Times in the future carry `estimated` too. The data part
  reads only `time_tag` and `kp` and drops every entry that does not fit. If none is left, the answer counts as a
  failure (the source has changed its shape once before).
- Terms: the data access page (`https://www.swpc.noaa.gov/content/data-access`, redirects to
  `www.spaceweather.gov`) only names the addresses of the data service, no terms of its own. The notice of the US
  National Weather Service applies, which the centre belongs to (`https://www.weather.gov/disclaimer`):
  "The information on National Weather Service (NWS) Web pages are in the public domain, unless specifically noted
  otherwise, and may be used without charge for any lawful purpose so long as you do not: 1) claim it is your own
  […], 2) use it in a manner that implies an endorsement or affiliation with NOAA/NWS, or 3) modify its content and
  then present it as official government material."
- On frequency the same notice says: "Know your data refresh frequency", "Request only the data that you need",
  and after a failure retry at most once a minute. The data part asks **once an hour** (`interval_s` 3600), never
  more often than every ten minutes (`min_gap_s` 600, also after an error), and not at all when "Aurora" is
  switched off or it does not get dark at the place.
- Credit: the large view names "Kp forecast: NOAA SWPC" as soon as a forecast is shown. The levels "possible" and
  "likely" are this plugin's own assessment, not a statement by NOAA. The view therefore names the forecast Kp and
  its own threshold separately and ends with "A forecast, not a promise."

### Cloud cover: Open-Meteo

- Address: `https://api.open-meteo.com/v1/forecast?latitude=…&longitude=…&hourly=cloud_cover&forecast_days=3&timeformat=unixtime`,
  no key. Answer (recorded in `tests/data/cloud_cover.json`): `hourly.time` (Unix seconds) and
  `hourly.cloud_cover` (percent).
- Terms: as for the weather plugin, see `docs/data-sources.md` (free for non-commercial use, data under
  CC BY 4.0, credit next to the data). The large view names "Cloud cover: Open-Meteo.com (CC BY 4.0)" as soon as
  it shows a cloud cover.
- **Why at all:** under a closed cloud deck every announcement is a false alarm. Cloud cover can be included
  without a second dependency: the same host and the same terms as the weather, one small request. It is asked
  **only when something would be announced otherwise** (so never on most days), then once an hour. From a mean of
  80% over the hours of the window the sky counts as overcast, and the card is missing. The threshold is high
  because cloud forecasts are coarse and a half covered sky has gaps. If the cloud cover cannot be fetched, the
  announcement goes out without it, and the data part reports `incomplete` so that the service asks again soon.
  Can be switched off ("Skip overcast nights").

### Shooting stars: own table

No source at runtime. The table in `showers.py` was put together for this plugin from commonly known astronomical
numbers. Single measurements are facts. No foreign table was taken over.

| Shower | Id | Active | Solar longitude of the peak | Peak around | Radiant (RA, Dec.) | Zenithal rate | km/s | Decay per degree |
|---|---|---|---|---|---|---|---|---|
| Quadrantids | `quadrantids` | 28 Dec to 12 Jan | 283.15° | 3/4 January | 230°, +49° | 80 | 41 | 2.5 |
| Lyrids | `lyrids` | 14 to 30 Apr | 32.3° | 22 April | 271°, +34° | 18 | 49 | 0.22 |
| Eta Aquariids | `eta_aquariids` | 19 Apr to 28 May | 45.5° | 5/6 May | 338°, −1° | 50 | 66 | 0.08 |
| Southern Delta Aquariids | `delta_aquariids` | 12 Jul to 23 Aug | 127.0° | 30 July | 340°, −16° | 25 | 41 | 0.09 |
| Perseids | `perseids` | 17 Jul to 24 Aug | 140.0° | 12/13 August | 48°, +58° | 100 | 59 | 0.35 |
| Draconids | `draconids` | 6 to 10 Oct | 195.4° | 8/9 October | 262°, +54° | 5 | 20 | 2.0 |
| Orionids | `orionids` | 2 Oct to 7 Nov | 208.0° | 21 October | 95°, +16° | 20 | 66 | 0.12 |
| Leonids | `leonids` | 6 to 30 Nov | 235.27° | 17 November | 152°, +22° | 15 | 71 | 0.39 |
| Geminids | `geminids` | 4 to 20 Dec | 262.2° | 14 December | 112°, +33° | 150 | 35 | 0.7 |
| Ursids | `ursids` | 17 to 26 Dec | 270.7° | 22 December | 217°, +76° | 10 | 33 | 0.6 |

Where the values come from and what they were checked against:

- **Period, solar longitude, radiant, rate, speed:** written down from prior knowledge, then compared with the
  "List of meteor showers" of the English Wikipedia (`https://en.wikipedia.org/wiki/List_of_meteor_showers`, read
  on 26 November 2026 in a text rendering of the page that gave the rows). Eight of the ten showers agree in all
  columns (right ascension there in hours, here rounded to whole degrees). Differences: the Delta Aquariids are
  listed there with 128° instead of 127° (no effect, the shower decays very slowly). The **Lyrids were missing in
  that rendering** and are unchecked prior knowledge. The calendar of the International Meteor Organization
  (`https://www.imo.net/resources/calendar/`) answered 404 and was not read.
- **Decay per degree** (how fast the rate falls next to the peak: to a tenth after `1 / value` degrees of solar
  longitude, so about that many days): **unchecked prior knowledge**, rounded, per shower the more cautious value
  of rise and fall. It decides whether the nights next to the peak are announced.
- **Names and the two sentences per shower** (`texts/de.json`, with the parent bodies): prior knowledge, the
  parent bodies compared with the same Wikipedia list (for the Delta Aquariids it names a different comet. The
  sentence in the plugin therefore names none).

**The peak is calculated, not looked up.** A shower has its peak when the Earth crosses the densest part of its
orbit, at a fixed ecliptic longitude of the sun, not on a fixed date. The moment moves by about six hours every
year and jumps back with the leap day. `showers.peak_near` searches for the instant at which
`frame_kit.astro.sun_longitude_deg` reaches the longitude of the shower. One thing has to be kept in mind: tables
give the longitude for the equinox J2000.0, the kit counts from the equinox of the day. The difference
(precession, 1.397° per century) is subtracted. Without that every peak in 2026 would be about nine hours too
early. Checked against three peaks as they were announced for 2025 (prior knowledge from the IMO calendar, not
read again): Quadrantids 3 January 15:00 UT, Perseids 12 August 20:00 UT, Geminids 14 December 08:00 UT. The
calculation hits all three to within half an hour.

## What is calculated

**The night** (`night.py`): the day from one solar noon to the next, in steps of ten minutes. It is dark as long
as the sun is lower than −18° (astronomical). Where it does not get there, −12° counts (nautical). Where it does
not reach that either, there is no night (`night: null`) and no announcement. In addition the altitude of the moon
in every step and its illuminated fraction. The night meant is the one that is running or begins next.

**Shooting stars** (`meteors.py`): the rate in the tables holds for a flawless sky with the radiant in the zenith.
What a person sees at home is much less. For every dark step of the night:

    zenithal rate × 10^(−decay × distance of the solar longitude from the peak)
                  × sin(altitude of the radiant)          (below the horizon: 0)
                  × (1 − 0.75 × illuminated fraction)     (only while the moon is above the horizon)
                  × 0.5                                   (ordinary sky instead of a flawless one)
                  × 0.5                                   (only if the night gets no darker than nautical)

The shower with the best hour is announced if that hour reaches **at least 10 per hour**, and only within its
period. No number is passed on, only a level: `some` (from 10: "a shooting star every few minutes"), `many` (from
25: "a shooting star every minute or two"), `plenty` (from 60: "more than one shooting star a minute"). The window
is the connected time around the best hour with at least half the best rate, the direction is that of the radiant
in the middle of the window.

What follows from this (recalculated for 2026 to 2028, pinned in the tests): in Berlin the Perseids are announced
(night of the peak "many", the nights before and after "some"), the Geminids and the Quadrantids, the last only in
years in which their short peak falls into the night. Lyrids, Orionids, Leonids, Ursids and Draconids stay below
the threshold: 20 per hour under an ideal sky are too few at home for an announcement. At full moon "some" is left
of the Geminids. In the southern hemisphere (Sydney) the Eta and Delta Aquariids are announced, the Perseids never
(their radiant does not rise there).

**Aurora** (`aurora.py`): the Kp index measures the disturbance of the Earth's magnetic field in steps of three
hours, from 0 to 9, for the whole Earth. The aurora forms a ring around the magnetic pole. The larger Kp, the
further it reaches towards the equator. NOAA's rule of thumb ("Tips on Viewing the Aurora",
`https://www.spaceweather.gov/content/tips-viewing-aurora`, read on 26 November 2026 in a text rendering of the
page): "At Kp = 0, the equator ward edge of the auroral oval is approximately 66 degrees", "it moves equatorward
about 2 degrees for each level of Kp", down to "Kp of 9 at 48 degrees magnetic latitude", and: "the relationship
between Kp and auroral latitude are approximate and represent averages". The latitude is the geomagnetic one
(`frame_kit.astro.geomagnetic_latitude_deg`), in the southern hemisphere its absolute value.

| Level | Condition (edge = 66° − 2° × Kp) | Berlin (52.2° magnetic) |
|---|---|---|
| `likely` "likely" | the place lies on the edge of the ring or poleward of it | from Kp 6.9 |
| `possible` "possible" | the edge lies at most 2° poleward of the place | from Kp 5.9 |
| `unlikely` | otherwise, no announcement | |

Reason for the 2°: NOAA writes that from an open hill the aurora can still be seen "when it is 1000 km (600
miles) further north". That would be about 9° and would mean an announcement for Berlin from Kp 2.4, so on very
many nights. In practice it is visible in Central Europe only during strong storms, low on the northern horizon.
2° is a cautious approach of our own: Kp 6 and more is forecast only a few times a year.

The setting **Aurora sensitivity** shifts both thresholds by one Kp level: "Cautious" +1 (Berlin: possible from
6.9, likely from 7.9), "Normal" 0, "Early" −1 (Berlin: possible from 4.9). Even "Early" stays far behind NOAA's
1000 km.

Further thresholds (Munich 48.2° magnetic: possible from 7.9. Stockholm: from 3.0. Tromsø: below 0, so every dark
night there is "likely", which is true but announces daily. Whoever does not want that chooses "Cautious" or
switches the aurora off). What counts is the largest Kp of the three-hour steps that still lie ahead **and** fall
into the dark hours (sun below −12°). A storm in broad daylight does not count. The window reaches from the first
to the last step that reaches the threshold "possible", cut to the darkness.

If the request fails, the last forecast stays valid for at most **six hours**, with `incomplete` so that the
service asks again soon. After that, better no announcement than one from old numbers (`aurora: null`,
`error: "unavailable"`, `incomplete` so that the service asks again).

**When the card is there and when it calls for attention.** The data part names points in time, the display
compares them with the clock:

- `night.show_from`: two hours after solar noon, the afternoon. From then on the card is there until the last
  window is over. Under an overcast sky (`clouds.overcast`) it is missing.
- `alert_at` per announcement: half an hour before the window begins. From then on the card is `urgent` until the
  window ends. During night rest the frame shows nothing and does not bring a card to the front either. If the
  window begins **during** night rest (`context.night`), the card therefore calls for attention one hour before
  night rest begins: with night rest from 11 pm and Perseids from 23:16 it comes to the front at 10 pm. If night
  rest ends while a window is still running, the frame treats that as newly announced.
- The clock of the display rests as long as the card is not in front. So that it still appears and calls for
  attention in time, the data part asks for a run shortly after the next of these points in time (`show_from`,
  `alert_at`, start and end of a window. `next_s`, if it lies within the hour). The service starts it ten minutes
  after the last one at the earliest (`min_gap_s`).

## Settings

| Key | Type | Default | Meaning |
|---|---|---|---|
| `meteors` | switch | on | announce shooting stars |
| `aurora` | switch | on | announce the aurora. Off: NOAA is not asked |
| `sensitivity` | choice `cautious`, `normal`, `early` | `normal` | sensitivity for the aurora (see above) |
| `clouds` | switch | on | do not announce under an overcast sky. Off: Open-Meteo is not asked |

From the frame the plugin needs the place (`place`), the night rest (`night`) and the permission to call for
attention (`attention`). Without a place: `setup` with the id `place` (the sentence for it is under `messages` in
`plugin.json`). `network_optional`: without a network the shooting stars are still calculated.

## Shape of `data`

```json
{
  "place": {"lat": 52.52, "lon": 13.405},
  "night": {
    "sunset": 1782326281, "sunrise": 1782359124,
    "dark_from": 1782335558, "dark_until": 1782349843, "depth": "astronomical",
    "show_from": 1782306383,
    "moon": {"illuminated_percent": 84, "up": [[1782326312, 1782342547]]}
  },
  "meteors": {
    "shower": "perseids", "peak": 1782353493, "zenith_rate": 100, "speed_km_s": 59,
    "active_from": "07-17", "active_until": "08-24", "level": "many",
    "from": 1782335783, "until": 1782349843, "azimuth_deg": 48, "altitude_deg": 45,
    "moonlit": false, "alert_at": 1782331200
  },
  "aurora": {
    "level": "possible", "kp_max": 6.33, "possible_kp": 5.9, "likely_kp": 6.9,
    "magnetic_latitude": 52.2, "from": 1782334800, "until": 1782353183, "azimuth_deg": 0,
    "kp": [[1782324000, 2.33], [1782334800, 6.33], [1782345600, 6.0]],
    "fetched": 1782306000, "alert_at": 1782331200
  },
  "clouds": {"percent": 20, "overcast": false},
  "upcoming": [{"shower": "geminids", "peak": 1797256294, "zenith_rate": 150}],
  "fetched": 1782306000,
  "error": null
}
```

- Times are Unix seconds. `night` is `null` when it does not get dark. `sunset` and `sunrise` are `null` where
  the sun does not cross the horizon (polar night). `depth`: `astronomical` or `nautical`. `moon.up`: the times
  between dusk and dawn in which the moon is above the horizon.
- `meteors` is `null` when no shower reaches the threshold. `level`: `some`, `many`, `plenty`. `azimuth_deg` and
  `altitude_deg`: where the radiant stands in the middle of the window (0 north, 90 east). `moonlit`: the moon
  takes away more than a quarter in the window.
- `aurora` is `null` without a usable forecast (then `error: "unavailable"`) and when the aurora is switched off.
  `level`: `unlikely`, `possible`, `likely`. With `unlikely`, `from`, `until` and `alert_at` are `null`.
  `azimuth_deg`: towards the magnetic pole of the own hemisphere (0 in the north, 180 in the south). If the place
  lies more than 8° poleward of the edge of the ring (`OVAL_WIDTH_DEG`, roughly: above the polar cap, for example
  on Svalbard), the other way round. `kp`: the steps of the night as `[start, Kp]`.
- `clouds` is `null` when there is nothing to announce, the setting is off or the request failed.
- `upcoming`: the next four peaks of the year for "Next".

## What the views show

- **Card:** "Tonight", per announcement the name ("Perseids", "Aurora possible") and a sentence ("Best view from
  11 pm, looking north-east", "Look north from 11 pm", while the window is running: "Best view until 3 am, looking
  north-east"). Times are rounded to full hours, directions to eight. Narrow: short names and "from 11 pm · NE".
  Missing (`empty`) as long as nothing is coming up.
- A window whose start and end fall on the same full hour (a few minutes short) reads "around 4 am" instead of
  "from 4 am to 4 am".
- **Large view "Night sky":** timeline from sunset to sunrise with darkness, moon and the windows, one line for
  the present moment. Per announcement name, time and direction with a small compass, for shooting stars the
  level to expect and two sentences about the shower, for the aurora the forecast Kp and the thresholds of the
  place. Below that, quietly, the cloud cover and, when an aurora is unlikely, why. "Next" with as many coming
  showers as there is room for. The source line. Nothing moves. The clock of the view advances once a minute and
  rests as long as the view is not visible.

## Checks and examples

- The example states in `tests/data/` (`example`, `aurora`, `both`, `quiet`, `overcast`) are outputs of the data
  part for Berlin on 12 August 2026 or 2027 with an invented Kp forecast and cloud cover, shifted by whole days to
  **24 June 2026**, the day on which the layout check and the screenshots stop the clock (10:09), and with
  `show_from` set to 10:00 so that the card is there in the pictures. So they show Perseids in June. Their times
  of day are real, their date is not.
- "Nothing going on, the card is missing" has no view in `tests/views.json`: the layout check requires the card of
  every view to be visible. The case is covered in the tests of the display part and as a large view
  (`large-quiet`).

**Not checked:**

- The data part ran once against the real NOAA address (`./check-plugin nightsky --online`, 26 November 2026): it
  delivered `data` with a forecast (872 bytes instead of 630 without a network). The answer recorded on the same
  morning gives `unlikely` for Berlin (largest Kp of the night 5.0). The plugin has seen **no real event** so far:
  whether the aurora thresholds fit a place only a geomagnetic storm will show, whether the levels of the shooting
  stars fit only a peak will show (the next major one: Geminids, 14 December 2026).
- The cloud cover of Open-Meteo is only asked when there is something to announce. So this has not yet run
  against the real address in the data part (the shape of the answer is recorded).
- The geomagnetic pole of the kit moves. The thresholds move with it.
- On the device: whether the card in the stack comes to the front at the stated time (the rules of the stack are
  checked by `display/tests/logic/tst_urgent.qml`, the interplay with this plugin by nothing).
