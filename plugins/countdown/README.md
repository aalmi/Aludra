# Plugin `countdown`: day counter

Counts the days until the dates of the user and since them, and reports round numbers by itself
(„Heute 1000 Tage Mia", „3 Jahre Mia"). The small template for plugins of your
own is `plugins/example`. This is the full plugin.

## Source and its terms

None: the plugin asks nobody (`"network": []`). It calculates from the date of the device and the
entries of the user.

## Settings

| Key | Type | Values | Meaning |
|---|---|---|---|
| `events` | `list` (up to 20) | entries with the fields below, default `[]` | the days that are counted. Without a usable one the plugin answers `setup` |
| `events[].name` | `text` | 1 to 30 characters | what the day is |
| `events[].date` | `date` with year | `"2024-03-01"` | the day |
| `events[].kind` | `choice` | `since` (default, „Zählt seit"), `until` („Zählt hin") | whether the days since the day or the days until it are counted |
| `events[].yearly` | `switch` | default `false` | „Jedes Jahr": counting down, the day returns every year. Counting since, every anniversary is a mark |
| `milestones` | `switch` | default `true` | „Runde Zahlen hervorheben": whether round numbers are marks (only for entries that count since a day) |

Uses `attention`: on the day of an entry and on the day of a mark the card reports itself.

How an entry is read:

- `since` with a day still ahead counts down to it and then counts on from it (a birth that is
  expected). `until` without `yearly` that has passed stays in the list as over („vor 5 Tagen").
- `until` with `yearly` counts to the next return of the day. Its first time counts too.
- A day a month lacks is the first of the following month: the anniversary of 29 February is
  1 March in a year without one, and a month after 31 January is 1 March.
- An entry without a name or with a day that does not exist is left out. More than 20 are cut.

`setup` (then `data` is `null`): no usable entry. `events`, the key of the sentence under `messages`
in `plugin.json` („Für den Wachstumskalender in den Einstellungen einen Anlass eintragen.“).

## Round numbers

Kept short on purpose: a card that reports something every few weeks is no longer listened to.

| Mark | When | Why |
|---|---|---|
| days since a day | 100, 500, then every full thousand (1000, 2000 … 10 000 …) | the numbers people actually name. A thousand comes every 2.7 years |
| full years | with `yearly` every one. Otherwise the 1st and every 5th (5, 10, 15 …) | a birthday is wanted every year, „seit 7 Jahren im Haus" is not |

Not marks: weeks (1000 weeks are 7000 days and so already a mark, and 100 weeks are 700 days, which
nobody counts), months, repdigits like 1111. With `milestones` off only the anniversaries of
entries with `yearly` remain. The day of an entry itself is always reported.

## `data`

| Field | Type | Meaning |
|---|---|---|
| `today` | string | the date of the device the values are counted for, `YYYY-MM-DD` (local time) |
| `entries` | list, up to 20 | the entries, in the order they are shown (below) |
| `entries[].name` | string | name, at most 30 characters |
| `entries[].state` | string | `until` (the day is ahead), `today` (it is today), `since` (days are counted since it), `past` (it was counted down to and is over) |
| `entries[].days` | integer | whole calendar days between today and `date`, never negative |
| `entries[].date` | string | the day counted to or from. With `yearly` and `until` its next return |
| `entries[].span` | object or `null` | only for `since`: `years`, `months`, `days` (the time since the day) and `weeks` (the same time in whole weeks) |
| `entries[].anniversary` | object or `null` | for `since` and `today` of such an entry: the next anniversary as `years`, `date`, `in_days` |
| `entries[].mark` | object or `null` | the mark reached today: `unit` (`days`, `years`) and `value` |
| `entries[].next` | object or `null` | the nearest mark to come of this entry: `unit`, `value`, `date`, `in_days` |
| `entries[].soon` | boolean | the day (`until`) or the next mark (`since`) comes within 14 days |
| `marks` | list, up to 12 | the marks to come of all entries, the nearest first: `name`, `unit`, `value`, `date`, `in_days` (at least 1) |

Order of `entries`: what is due today (the day itself or a mark), then what is soon (the nearest
first), then days ahead (the nearest first), then what is counted since (in the order of the
user), last what is over.

Examples: `tests/data/example.json` (an ordinary day), `soon.json`, `round.json`, `day.json`,
`single.json`, `many.json`.

The data part runs after a start, after a change of the settings, a few seconds after the next
local midnight (`next_s`) and otherwise every hour (`interval_s`). The hourly run is there because
the service counts its pauses on a clock that does not notice when the date of the device is
corrected: a wrong day lasts an hour at most, at the price of one short calculation an hour. Days are
calendar days of the device, so a day of 23 or 25 hours changes nothing. It keeps nothing across
restarts and writes no files.

## Notes for the display part

- Nothing is counted in the display: order, distances and marks come from `data`.
- The card shows the first entry large („Noch 23 Tage", „Seit 997 Tagen", „Vor 5 Tagen",
  „Heute", „Morgen", „Gestern", a mark today as „Heute · 1000 Tage", a mark that is soon as
  „In 3 Tagen · 1000 Tage") and below it as many further entries as fit.
- `urgent` is true while an entry is due today. The frame brings the card forward once and
  prefers it for a while.
- A narrow card (the bar of the portrait layout) sets the number smaller, puts the unit below
  it and the value of a row below its name.
- The large view lists every entry (further pages by a swipe): name, date, for `since` the time
  in years, months and days and, where the line has room, in weeks. Below them the next
  three marks. `anniversary` is not shown by itself: an anniversary that counts stands among
  the marks.
- Only entries that count since a day have marks, so a mark is always written as „Heute".
- Nothing moves.

## Tests

`./check-plugin countdown` runs everything and takes pictures. Singly:
`./check unit --only plugins/countdown/` and
`display/tools/run-test.sh plugins/countdown/tests/tst_countdown.qml`. `tests/views.json` lists
the views that are checked and photographed, `tests/data/` holds their example `data` (invented
names and dates), `tests/request.json` the request the data part is tried with in the starter of
the service.
