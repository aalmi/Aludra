# Plugin `weather`: current weather, forecast, air quality

Source: [Open-Meteo](https://open-meteo.com) (forecast and air quality, no key). Fetched every
20 minutes for the place of the frame (`context.place`). Forecast and air quality are two
requests. When one fails, the other one is kept and only the failed one is repeated, after the
growing pauses of the service (the run says `incomplete`, the failed part does not shorten
`next_s`, which would turn a source that is down for hours into a request every minute).

While a request fails, its last values stay visible for at most three hours (`MAX_AGE_S` in
`source.py`, with the reason there). After that the forecast is replaced by nothing to show and
`error` `unavailable` (the display says „Keine aktuellen Wetterdaten“), and old air quality is
dropped by its own age, also in the runs after the forecast was dropped. While the frame has no
network at all the data part does not run. The display part applies the same three hours with
the clock of the device (see the notes below), so the weather never shows a value as current
that is older than that.

## Terms of the source

Read on 25.11.2026: <https://open-meteo.com/en/terms>, <https://open-meteo.com/en/licence> and
the section "Citation & Acknowledgement" of <https://open-meteo.com/en/docs/air-quality-api>.
The whole review is `docs/data-sources.md`.

| Topic | What the terms say | Plugin |
|---|---|---|
| Use | free for non-commercial use, which includes home automation. Below 10 000 requests a day | 2 requests every 20 minutes, about 144 a day |
| Naming the source | data under CC BY 4.0: credit, a link to the licence, and "a link next to any location Open-Meteo data are displayed" | the large view says „Wetterdaten: Open-Meteo.com (CC BY 4.0)“ (`WeatherWords.creditForecast`). The tablet has no browser, so the address stands as text. The page for phone and computer shows no weather |
| Air quality and pollen | users must "provide a clear attribution to" the provider of the CAMS ENSEMBLE data and to Open-Meteo | whenever the large view shows these values it adds „Luft und Pollen: CAMS ENSEMBLE“ |
| Small card | none | names no source (a card has no footer). The large view is one tap away, and the page „Lizenzen und Quellen“ of the settings lists every source (`credits` in `plugin.json`) |

Selling devices with the image is commercial use and needs a contract with Open-Meteo.

## Settings

| Key | Type | Values | Meaning |
|---|---|---|---|
| `unit` | `choice`, display only | `celsius` (default), `fahrenheit` | unit the display shows. `data` is always in °C. The display converts (`°F = °C · 9/5 + 32`) |
| `motion` | `choice`, display only | `off`, `large`, `everywhere` (default) | „Bewegter Hintergrund“: whether the sky behind the weather moves. `off`: a still picture everywhere. `large`: only the large view moves. `everywhere`: the card plays its sky briefly as well (see below) |

Context used: `place`. Without a place the plugin answers `setup` with `place`, the key of the
sentence under `messages` in `plugin.json` („Für das Wetter in den Einstellungen einen Ort
wählen.“), and `data` is `null`.

## `data`

All temperatures are °C as delivered by the source (not rounded). Weather codes are WMO codes
(0 = clear … 99 = thunderstorm with hail, texts in `WeatherWords.qml`, symbols in `WeatherIcon.qml`).

| Field | Type | Meaning |
|---|---|---|
| `place` | object | `lat`, `lon` (numbers): the place this data was fetched for |
| `current` | object or `null` | `null` when the forecast is older than three hours (see `error`) |
| `current.temperature_c` | number | temperature now |
| `current.code` | integer | weather code now |
| `current.is_day` | boolean | it is day at the place (sun or moon symbol) |
| `current.wind_speed_kmh` | number or `null` | wind 10 m above the ground, km/h. `null` when the source has none |
| `current.wind_direction_deg` | number or `null` | where the wind comes from, degrees clockwise from north (270 = from the west) |
| `days` | list, up to 7 | today first |
| `days[].date` | string | calendar day at the place, `YYYY-MM-DD` |
| `days[].code` | integer | weather code of the day |
| `days[].min_c`, `days[].max_c` | number | lowest and highest temperature of the day |
| `hours` | list, up to 10 | the current hour first, then hour by hour |
| `hours[].time` | integer | start of the hour, Unix seconds |
| `hours[].hour` | integer | hour of the day at the place, 0 to 23 |
| `hours[].temperature_c` | number | temperature |
| `hours[].code` | integer | weather code |
| `hours[].is_day` | boolean | day or night |
| `uv_index_max` | number or `null` | highest UV index today |
| `sun` | object or `null` | `rise`, `set` (Unix seconds): sunrise and sunset of today at the place, calculated (`frame_kit.astro`). `null` on a day without either (polar day and night) |
| `moon_phase_deg` | number | angle moon-sun at noon of today, 0 new moon, 90 first quarter, 180 full moon, 270 last quarter. Calculated, so it changes once a day |
| `air` | object or `null` | `null` until the air quality request has succeeded once for this place |
| `air.european_aqi` | number or `null` | European air quality index (0 = good, above 100 = extremely poor) |
| `air.pollen` | list or `null` | only kinds with a value above 0, strongest first. `null` where the source has no pollen forecast (outside Europe) |
| `air.pollen[].kind` | string | `alder`, `birch`, `grass`, `mugwort`, `olive`, `ragweed` |
| `air.pollen[].grains_m3` | number | grains per m³ |
| `fetched.forecast` | integer or `null` | when the forecast was fetched, Unix seconds. `null` once it was dropped for its age |
| `fetched.air` | integer or `null` | when the air quality was fetched |
| `error` | string or `null` | `unavailable`: the forecast source has failed for more than three hours, so `current` is `null`, `days` and `hours` are empty and `uv_index_max` is `null`. Otherwise `null` |

Example:

```json
{
  "place": {"lat": 52.52, "lon": 13.405},
  "current": {"temperature_c": 7.4, "code": 3, "is_day": true,
              "wind_speed_kmh": 14.8, "wind_direction_deg": 247.0},
  "days": [
    {"date": "2026-11-25", "code": 61, "min_c": 2.1, "max_c": 9.0},
    {"date": "2026-11-26", "code": 3, "min_c": 0.4, "max_c": 5.2}
  ],
  "hours": [
    {"time": 1795600800, "hour": 11, "temperature_c": 7.4, "code": 3, "is_day": true},
    {"time": 1795604400, "hour": 12, "temperature_c": 8.1, "code": 61, "is_day": true}
  ],
  "uv_index_max": 0.85,
  "sun": {"rise": 1795589097, "set": 1795618921},
  "moon_phase_deg": 191.5,
  "air": {"european_aqi": 21, "pollen": [{"kind": "grass", "grains_m3": 2.0}]},
  "fetched": {"forecast": 1795599700, "air": 1795599700},
  "error": null
}
```

## Notes for the display part

- A failed request leaves `status` `ok` (the data part answers `incomplete` and keeps its last
  values). `status` `stale` only follows when the data part fails without anything to keep, and
  then shows the last `data` it sent.
- The display part checks the age itself, by the clock of the device (`WeatherModel.qml`): the
  data part drops old values only when it runs, and without a network it does not run. Three
  hours after `fetched.forecast` it shows no forecast and the sentence of `unavailable`. Three
  hours after `fetched.air` no air quality. Days that have ended and hours that are over are
  left out (after midnight the first day of the data is yesterday until the next fetch), and
  the UV index only counts while the first day of the data is today.
- The large view names the sources of whatever it shows, the air quality also without a
  forecast.
- `error` names a problem as a word. The sentence is `problems` in `texts/<language>.json`. It
  stands where the condition stands, in card and large view.
- Day names, „Jetzt“, „14 Uhr“ and the pollen names are texts of the display, not of the data.

## The moving sky

Behind card and large view the weather shows as a sky, in the manner of a weather app (not a
copy of one): a gradient for the weather and the time of day (day, dawn and dusk from `sun`,
night), the sun with a soft glow and slowly turning rays, or the moon in its phase
(`moon_phase_deg`, lit side mirrored south of the equator) with twinkling stars, two layers of
drifting clouds, fog in bands, rain in three layers, snow and hail, and in a thunderstorm now and
then a soft brightening of the clouds (never a bright flash: the frame stands in a living room).
The wind (`wind_speed_kmh`, `wind_direction_deg`) slants rain and snow and drives clouds and
fog. East is to the right, as on a map. All values of the look are in `WeatherLook.qml`
(`sky…`). Which code gets which sky is `skyCodes` there.

| Part | Role |
|---|---|
| `WeatherScene.qml` | what the sky shows now: kind of sky for the code, colours for the time of day, wind |
| `WeatherSky.qml` | draws it with one fragment shader (`shaders/sky.frag`, baked for GLSL 100 es, 120, 150) and moves it |
| `WeatherClock.qml` | the time of the sky: a step at most every 33 ms, eased in and out |
| `assets/sky-noise.png` | soft noise that tiles, for clouds and fog. Made by `tests/sky_noise.py`, checked by `tests/test_sky_noise.py` |

How it moves, and when it rests:

- **Two passes, about 30 frames per second.** The clouds, soft and the most work (six reads of
  the noise per pixel), are drawn at half the resolution in each direction
  (`skyCloudResolution`, shaders/sky_clouds.frag) into a texture. One shader draws everything
  else over the whole view at full resolution and reads the clouds from that texture, smoothly
  filtered. Nothing of the sky is a QML item that moves. A timer moves the sky on every
  `skyStepMs` (33 ms), and the display draws only then. Everything else on the screen keeps its
  own rate. Not a FrameAnimation that skips every second frame: in the container a running
  FrameAnimation made the display draw every frame even when nothing had changed (57 instead of
  30 frames per second under Wayland, measured with a frame counter). With the timer it drew 30.
  A step may land a display frame early or late. Its length is taken from the clock, so the
  speed stays right. The QML side hands the shader only shares of periods (never the time
  itself), so nothing loses precision or jumps after hours.
- **Large view:** moves while it is open (`active`), unless `motion` is `off`.
- **Card:** never moves for long. When it comes into view (`active` becomes true) or the
  weather changes in kind (another sky, day turns to night, the wind turns), it plays its sky
  for `skyPlayMs` (7 s), easing in and out, and then stands as a still picture. Rain and snow
  stay in it at `skyRestParticles`. Only with `motion` `everywhere`.
- **Rest:** nothing runs while a part is not `active` (out of view, settings open, night rest),
  without shaders (a still gradient stands in) or while the clock of the device is stopped for
  checks and reference pictures. `tests/tst_weather_sky.qml` counts the frames that reach the
  window: a card that has played, a closed large view and `off` draw none. Around sunrise and
  sunset the colours of a sky in view still change at each minute tick, one frame a minute, so
  the test gives its weather noon at the time it runs.

**Text in front of the sky.** The skies are deep enough for white text: measured in the
container on pictures of the sky alone (brightest tenth of the background behind each band of
text of the large view, WCAG 2), white text keeps a contrast of at least 4.5 in every weather,
the quiet text of the frame (`colorTextSecondary`) at least 2.4 by day and 4.1 by night. The sky
is darker at the top and at the bottom (`skyScrim`), where most of the text stands.

**Measured on the device (27.11.2026, one view):** the large view right after opening 43.5 % of
a core at 33 frames per second, frame time 30 ms (135 of 163 frames over 20 ms), most likely because the GPU did not
keep up. Since then the shader reads the noise at the point of a cloud layer once for body and
top (six reads per pixel instead of eight where there are clouds) and works out the angle of the
sun's rays only within their reach. The picture is the same to the pixel. In the container
(llvmpipe, one thread, the sky alone at nine times its pixels) that took 40 to 70 % off the time
of the shader by day. On the tablet the saving of the rays is certain, that of the reads depends
on whether the driver had already merged them. Measured on the tablet afterwards
(27.11.): still 31 ms per frame whatever the clock of the processor and the graphics: bound by
the GPU. So the clouds went into a pass of their own at half the resolution. In the container
(llvmpipe, one thread, nine times the pixels, two rounds each, minus the time without sky) the
shader time fell from 1.9 to about 0 s for a cloudy day, 2.9 to 0.9 s for rain with wind, 2.6
to 0.7 s for fog, 2.5 to 0.6 s for partly cloudy and 3.9 to 2.0 s for snow (the flakes stay at
full resolution). A clear night costs the same. The picture departs by a mean of 0.1 of 255
steps, at most 11 steps in single pixels at the edges of the finest clouds. `display/tools/measure_views.py` measures it.
The moving sky is on by default (`motion` defaults to `everywhere`, by design): measured on
the tablet on 27.11.2026, the large view at clear night ran at 60 frames/s with 16.7 ms per frame
and 45 % of a core. Still to be measured on the tablet,
each in the large view in landscape for 12 s: clear by day, clear by night (moon and stars),
partly cloudy, rain with strong wind, snow, thunderstorm. And the card while it plays and after
(then it should cost what the standing picture costs). Expected from
earlier measurements on the tablet: a frame costs the processor about 6 to 8 ms whatever it shows, so 30
frames per second should cost about 20 to 25 % of a core. The shader itself works on the GPU (up
to seven reads of the noise texture per pixel for clouds and fog, a few hash functions per layer
of rain or snow). What that costs there is not known. If the GPU cannot keep up, `skyStepMs`
and the number of layers are the levers.

## Tests

`./check unit --only plugins/weather`: recorded answers of the source are
in `tests/data/`. No test needs the internet.
