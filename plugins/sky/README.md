# Plugin `sky`: sun and moon

Pure calculation, no network: moon phase, next full and new moon and, when the frame has a place
(`context.place`), today's rise and set of sun and moon. Recalculated every 10 minutes and right
after midnight.

Accuracy (formulas of low precision, taken over from the first service): sun times about one
minute, moon times a few minutes, phase angle below one degree.

## Settings

None. Context used: `place`. Without a place `sun` and `polar` are `null` and the moon has no rise
and set. The plugin never answers `setup`.

## `data`

Times are Unix seconds (UTC). "Today" is the calendar day of the device's time zone.

| Field | Type | Meaning |
|---|---|---|
| `place` | object or `null` | `lat`, `lon` (numbers) the times were calculated for. `null` without a place |
| `date` | string | the day the times belong to, `YYYY-MM-DD` |
| `sun` | object or `null` | `null` without a place and during polar day or polar night |
| `sun.rise`, `sun.set` | integer | sunrise and sunset today |
| `polar` | string or `null` | with a place but without `sun`: `day` when the sun does not set today, `night` when it does not rise. Otherwise `null` |
| `moon.phase_deg` | number | angle between moon and sun in degrees, one decimal: 0 = new moon, 90 = first quarter, 180 = full moon, 270 = last quarter |
| `moon.illuminated_percent` | integer | lit part of the disc, 0 to 100 |
| `moon.next_full`, `moon.next_new` | integer | time of the next full moon and new moon (the moment of the calculation to a minute, the calculation itself is right to about two hours) |
| `moon.rise`, `moon.set` | integer or `null` | moonrise and moonset today. `null` when there is none today and without a place (the moon also rises and sets in polar day and night) |
| `computed` | integer | when this was calculated |

Example:

```json
{
  "place": {"lat": 52.52, "lon": 13.405},
  "date": "2026-11-25",
  "sun": {"rise": 1795589040, "set": 1795618740},
  "polar": null,
  "moon": {
    "phase_deg": 191.0,
    "illuminated_percent": 99,
    "next_full": 1798066800,
    "next_new": 1796770800,
    "rise": 1795619520,
    "set": 1795595460
  },
  "computed": 1795600000
}
```

## Notes for the display part

- Without `sun` the place decides the sentence where the times of the sun stand: without a
  place „Für die Sonnenzeiten in den Einstellungen einen Ort wählen.“, with `polar` `day` „Die
  Sonne geht heute nicht unter.“, with `night` „Die Sonne geht heute nicht auf.“ The large view
  shows the times of the moon whenever there is a place.
- South of the equator the moon is seen upside down: the disc is turned by half a turn, its lit
  side included (`MoonSphere.southern`).
- The position of the sun on its arc is `(now - sun.rise) / (sun.set - sun.rise)`, limited to
  0…1. The sun is up between `rise` and `set`. The length of the day is `set - rise`.
- Names of the phase by `phase_deg` (as in API version 1): up to 6 and above 354 „Neumond“, up to
  84 „Zunehmende Sichel“, up to 96 „Erstes Viertel“, up to 174 „Zunehmender Mond“, up to 186
  „Vollmond“, up to 264 „Abnehmender Mond“, up to 276 „Letztes Viertel“, up to 354 „Abnehmende
  Sichel“.

## Tests

`./check unit --only plugins/sky`
