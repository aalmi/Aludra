# Plugin `earth`: earth now

The globe as it is lit right now: the day side shows the map of the earth, the night side the
lights of the cities, with a soft border between them. Pure calculation, no network. The card
shows the globe turned to the place of the frame, with a mark at the place and whether it is
day, twilight or night there. The large view shows it large, with three lines below it. A
finger turns the large globe. After it let go, the globe turns back to the place.

## Who calculates what

| | Data part (`source.py`, once an hour) | Display part (from its clock, once a minute) |
|---|---|---|
| Where the sun is in the zenith | at the moment `computed` (`frame_kit.astro.subsolar_point`) | now: the longitude goes on `360° / 86400 s` to the west since `computed`, the latitude stays |
| Day, twilight, night at the place | the state at `computed` and the list of what the sun does there in the next 48 hours (`events`) | the state now: what began with the last listed event that has passed |
| Next sunrise or sunset | in `events` | the first of them that lies ahead |
| What lies below the sun | none | a small table of its own (`EarthRegions.qml`) |

Why this split:

- The border between day and night moves 15 degrees an hour. The service may call a data part
  once a minute at the most, each time in a process of its own. The display has a clock. So
  the display moves the sun on: one subtraction, no formula of the sun. Within the hour
  between two calculations the equation of time drifts by about a second (0.005 degrees of
  longitude) and the sun's latitude by at most 0.017 degrees, less than a pixel of the globe.
- When the sun rises and sets does not follow from the clock by a subtraction. The data part
  calculates it (`astro.sun_times`, tested in Python) and lists it ahead, so that the display
  only looks up what has passed. The list reaches 48 hours ahead and is renewed every hour: the
  display stays right over any pause the service can have.
- The state is taken from the same events (the last one that passed), not from the height of
  the sun, so that state and list never contradict each other. Only where the sun crosses
  neither the horizon nor the height of twilight for days (polar day, polar night) the height
  of the sun decides, and where the height lies more than a degree outside the state of the last
  event: on the day a polar day begins the sun rises again shortly after midnight, a crossing
  the events (looked for around noon) miss. Without this the set of the evening before would
  leave a whole day of `twilight` under a high sun. The next hourly run corrects the state then.
- No `interval_s`: the data part says itself when it wants to run again (`next_s` 3600).

Accuracy (formulas of low precision of `frame_kit.astro`): the point below the sun a few
hundredths of a degree, rise and set about a minute, rougher near the poles. Twilight is the
civil one: the sun less than 6 degrees below the horizon.

## Settings

| Key | Type | Meaning |
|---|---|---|
| `turn` | switch, default off, `display_only` | The globe of the large view turns slowly round itself (a quarter of a degree every 160 ms, once round in four minutes), while nobody touches it and it is at 1×. Off, the globe stands still. **What the turn costs on the device has not been measured**, see "To measure on the device" |

Context used: `place`. Without a place the globe faces 20° N, 10° E, has no mark, and the
plugin says what lies below the sun. It never answers `setup`.

## `data`

Times are Unix seconds (UTC), angles degrees, north and east positive.

| Field | Type | Meaning |
|---|---|---|
| `computed` | integer | when this was calculated. `sun` and `state` hold for this moment |
| `sun.lat`, `sun.lon` | number | the point of the earth above which the sun was in the zenith, three decimals |
| `place` | object or `null` | `lat`, `lon` of the frame's place. `null` without a usable place |
| `state` | string or `null` | `day` (sun above the horizon, −0.833°), `twilight` (down to −6°) or `night` at the place. `null` without a place |
| `events` | list | what the sun does at the place within 48 hours after `computed`, in order of time: `{"at": <time>, "kind": "dawn" \| "rise" \| "set" \| "dusk"}`. `dawn` and `set` begin `twilight`, `rise` begins `day`, `dusk` begins `night`. Empty without a place and where the sun crosses neither height (polar day, polar night). Without `dawn` and `dusk` in bright summer nights |
| `earlier` | list | the same for the 48 hours before `computed`, up to `computed` itself. Read only when the clock of the device was set back after the data part ran: the state is then what began with the last of these before the new time |

Example (Berlin, 24 June 2026, 10:04:36 local time):

```json
{
  "computed": 1782288276,
  "sun": {"lat": 23.405, "lon": 59.459},
  "place": {"lat": 52.52, "lon": 13.405},
  "state": "day",
  "events": [
    {"at": 1782329612, "kind": "set"},
    {"at": 1782332624, "kind": "dusk"},
    {"at": 1782352442, "kind": "dawn"},
    {"at": 1782355451, "kind": "rise"},
    {"at": 1782416014, "kind": "set"},
    {"at": 1782419023, "kind": "dusk"},
    {"at": 1782438871, "kind": "dawn"},
    {"at": 1782441876, "kind": "rise"}
  ],
  "earlier": [
    {"at": 1782156799, "kind": "set"},
    {"at": 1782159813, "kind": "dusk"},
    {"at": 1782179597, "kind": "dawn"},
    {"at": 1782182610, "kind": "rise"},
    {"at": 1782243207, "kind": "set"},
    {"at": 1782246221, "kind": "dusk"},
    {"at": 1782266018, "kind": "dawn"},
    {"at": 1782269029, "kind": "rise"}
  ]
}
```

## Display part

- `EarthGlobe.qml` is the block `Sphere` of the frame with the two maps, the centre at the place
  of the frame (tilted 32 degrees at the most, so that the mark of a place far north stands
  above the centre and the tropics stay in view), `lightFrom(sun)` as the light and a mark
  placed with `project`. No shader of its own. Without shaders, and while the maps load,
  `Sphere` shows its flat stand-in: the day side blue, the night side nearly black, the mark on
  it.
- **Nothing moves by itself.** The picture changes once a minute, when `Tick` renews the time
  and the sun goes a quarter of a degree further (one frame). The test counts the frames: none
  between the minutes, in the card and in the large view.
- Fingers: see "Touch" below.
- The card loads both maps at 512 × 256 (`mapSourceSize`), the large view as they are.
- Times are shown in the time zone of the device.

## Touch

`EarthViewport.qml` holds the large globe and decides what a touch is. The rule: **a touch that
begins on the disc belongs to the globe**. Beside it (margin, text) the large view behaves like
any other.

| On the globe | 1× | zoomed in (up to 2.5×) |
|---|---|---|
| one finger sideways | turns it round its axis | turns it |
| one finger up or down | left to the frame (changes the view) | tilts it north or south (centre at most 80°) |
| two fingers | zoom around the point between them. Past 1× or 2.5× only 30 % of the way, springing back on release | the same |
| a tap | left to the frame (shows its buttons) | the same |
| a double tap | zooms to 2× on the point tapped | back to 1× and to the place |

How it is kept apart, by grabs, not by waiting:

- A `PointHandler` only watches. A `DragHandler` (one finger) takes the touch as soon as it has
  gone 6 screen pixels sideways, before the frame's `TouchArea` decides at 10 that it is a
  swipe. Taking the grab cancels the frame's `MouseArea`, so the frame never reports the swipe.
  Zoomed in, the drag handler takes up and down as well.
- **The point below the finger stays below it**, as on a map: at the grab the globe notes the
  point of the map below the finger (`unproject`), and with every movement it is turned (zoomed
  in: and tilted) so that this point lies below the finger again. So the globe moves with the
  finger by exactly its way, at any zoom. Past the rim it turns by the way on the sphere.
- **The frame may show the picture turned** (the tablet stands at 90 or 270 degrees). A
  `DragHandler` measures its axes, its threshold and its translation on the screen, not in the
  picture: an unturned test does not see it. Hence the positions come from `centroid`, which is
  in the coordinates of the globe, and at 1x the axis the handler may take is chosen at the press
  as the one that is sideways in the picture (`acrossOnScreen`). Tested in all four turns with
  the frame's `Surface` and touch events (`tests/tst_earth_turned.qml`).
- At 1x the watcher leaves a stroke to the frame that has gone 5 pixels mostly up or down (more
  than twice as far as sideways) first: the drag handler is switched off for that touch. Why to
  the frame: at 1x the globe has nothing to do with up and down, and the globe fills most of the
  view. A stroke up or down on it should change the view as everywhere else.
- A `PinchHandler` takes two fingers the same way.
- A single tap is the frame's. For the time of a double tap after it (the platform's interval)
  the next press is grabbed by the globe's `TapHandler` alone, so its tap zooms and the frame
  does not count it. (TapHandler starts counting anew when its grab policy changes, so the double
  tap is told by this armed state, not by `doubleTapped`.)
- The disc is the touch area (`containmentMask`), zoomed in as large as the globe is drawn.

After the fingers let go the globe goes back to the place at 1× in 0.9 s: after 1.2 s if it was
only turned, after 6 s without a touch if it was zoomed in (as in map apps, so that one can look
at what one zoomed to). Closing the view puts everything back at once. Pictures are drawn only
while fingers move and while the globe springs or goes back. The tests count them
(`tests/tst_earth_touch.qml`). Zoomed in or tilted, the globe blends the rows of its maps as
well (`smoothRows` of `Sphere`), but only at rest: while fingers or the way back move it, it
takes the nearest row (four reads per pixel instead of eight).

Why 2.5×: the maps are 2048 wide, so at 1× a texel covers about one screen pixel in the middle
of the large globe. At 2.5× about two and a half, which still looks like a soft photograph. At
3× the coastlines turn visibly coarse.

## Maps

`assets/earth-day.jpg` and `assets/earth-night.jpg`, 2048 × 1024 each, 583 kB together. Origin,
date and the wording of the terms: `assets/SOURCE.txt`. Recipe (macOS, `sips`, nothing of it is
part of the project):

```sh
curl -o earth-day.jpg https://svs.gsfc.nasa.gov/vis/a000000/a003600/a003615/earth_noClouds.0330.jpg
curl -o night.jpg https://assets.science.nasa.gov/content/dam/science/esd/eo/images/imagerecords/144000/144898/BlackMarble_2016_01deg.jpg
sips -z 1024 2048 -s format jpeg -s formatOptions 80 night.jpg --out earth-night.jpg
```

The map of the day is the file of the source as it is (already 2048 × 1024). The lights are
the colour version, not the grey one of the draft: it also shows the land faintly, so that the
night side is a dark earth rather than a black disc with dots. At quality 80 it has 227 kB
(quality 70: 194 kB, 85: 263 kB). The night side shows it brightened (`nightShare` in
`EarthLook.qml`). The map of the day shows one month (May) all year.

## To measure on the device

Nothing of this plugin has run on the tablet. Open, in the order of what matters:

1. **Standing:** load of the display with the card in view and with the large view open. It
   should be that of a standing picture, since no frame is drawn between the minutes.
2. **While a finger turns or zooms the globe:** load and frame rate in the large view (limit:
   45 % of one core). The shader samples two maps of 2048 × 1024 per
   pixel of a disc of about 470 pixels, zoomed in over the whole area of the globe and with
   blended rows (eight reads per pixel). The moon (one map of 512 × 256, 150 points) is the only
   measured relative. And real fingers: whether 6 pixels sideways take the globe early enough
   and a pinch feels right.
3. **Slow turn (`turn`):** the same, at about six frames a second. Until it is measured the
   setting stays off by default. If it is too dear, `turnStepMs` in `EarthLook.qml` is the
   screw.
4. **Graphics memory:** two textures of 2048 × 1024 (about 8 MB each uncompressed) while the
   large view is open, two of 512 × 256 (0.5 MB each) for the card. Whether the large ones are
   freed after closing.
5. **Loading:** how long the stand-in shows before the maps are decoded (card and large view),
   and whether opening the large view stutters when the two large textures are uploaded.
6. Whether the Intel driver draws the shader of `Sphere` with a map of the night at all (the
   branch has only run on software GL), and a real finger on the globe (touch, not mouse).

## Tests

`./check-plugin earth`: data part against known astronomy (equinoxes, solstices, equation of
time, sunrise and sunset in Berlin, polar day and night), display part (`tests/tst_earth_model.qml`:
mapping of `data`, the clock, the regions, the sentences. `tests/tst_earth.qml`: card and large
view, the place in view and lit as the time says, the finger, frames counted while standing).
