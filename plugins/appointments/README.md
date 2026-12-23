# Plugin `appointments`: family calendar

Shows the next appointments of up to five calendars, day by day. It only reads: nothing is ever
written into a calendar.

## Source and its terms

The calendars of the user, as iCalendar files (RFC 5545) behind an address the user enters. No host
is named in `network`. The data part may reach the hosts of those addresses only. Every common
calendar offers such an address:

| Provider | Where |
|---|---|
| Google | settings of the calendar, "Secret address in iCal format" |
| Apple iCloud | share the calendar, "Public Calendar" (`webcal://` is taken as `https://`) |
| Outlook | publish the calendar, "ICS" link |
| Nextcloud | share link of the calendar, "Copy subscription link" |

The address is a secret (`"secret": true`): whoever has it reads the calendar. It lies in
`secrets.json`, no surface gets it back, and it appears neither in `data` nor in the log. A
calendar that needs a user name and a password cannot be read, nor one in the home network.

## Settings

| Key | Type | Values | Meaning |
|---|---|---|---|
| `calendars` | `list` (up to 5) | entries with the fields below, default `[]` | the calendars. Without one the plugin answers `setup` |
| `calendars[].address` | `url`, secret | `https` | where the file lies |
| `calendars[].name` | `text` | up to 30 characters | left empty, the name from the calendar |
| `calendars[].colour` | `choice` | `blue`, `green`, `orange`, `red`, `purple`, `teal`, `yellow`, `pink` | the bar before its appointments |

A new or changed entry is fetched and read to the end once before it is stored (`check`). The sentences for what can be
wrong stand under `messages` in `plugin.json`.

## How it is fetched

Every 30 minutes, 6 MB per calendar at most. All calendars together get 24 seconds, each its share
for fetching and reading (`effort.py`). If one does not answer, or its file is cut off, its
appointments of the last run stay and the run is `incomplete`. If none answers, the run fails and the
service keeps the last result. A file that cannot be read, costs too much time or holds too much
is `unreadable` and leaves the other calendars alone. 401, 403, 404, 410 and an answer that is no
calendar mean that the address leads nowhere any more (`denied`): that is said, not tried again
at once.

## What is read

- Appointments with a time, whole days, several days, in any time zone: by its IANA name, else as
  the file describes it (`VTIMEZONE`, as Outlook writes it). A time without a zone is the time of
  the frame.
- Repetitions by day, week, month and year with every part of the standard except the number of the
  week and repetitions within a day (`BYWEEKNO`, `BYHOUR` and smaller), extra days and days taken
  out, single appointments that were moved, changed or cancelled.
- A repetition that is not understood shows its first day only. Where an appointment was changed
  "from here on" (`THISANDFUTURE`), the ones after it are left out. An `EXRULE` is not followed.
  All this, and an appointment or a day taken out that cannot be read, sets `partly`, and the large
  view says so.
- Notes, guests and attachments are never passed on.

| Module | What it does |
|---|---|
| `lines.py` | the form of the file: folded lines, parameters, parts inside parts |
| `moments.py`, `zones.py` | days, times, durations, time zones |
| `rules.py` | the days of a repetition. Tested with the examples of the standard |
| `events.py` | the appointments within a span of days |
| `effort.py` | how long one calendar may take |
| `calendars.py`, `checking.py`, `source.py` | the settings, the trial before storing, the run |

## `data`

| Field | Type | Meaning |
|---|---|---|
| `calendars[]` | list | the calendars in the order of the user |
| `….id` | string | digest of the address, to find its appointments again after a failure |
| `….name`, `….colour` | string | as chosen |
| `….state` | string | `ok`, `stale` (not reached, the last appointments stand), `denied` (the address leads nowhere), `unreadable` |
| `….as_of` | integer or `null` | when it was read last, in seconds since 1970 |
| `….partly` | bool | some of its appointments could not be read, or not exactly |
| `cut` | bool | there are more appointments than `events` holds |
| `events[]` | list, up to 200 | the appointments of the next 30 days, by day, whole days first |
| `….title`, `….place` | string or `null` | up to 120 and 80 characters, one line |
| `….starts`, `….ends` | integer or `null` | seconds since 1970, `null` for whole days |
| `….first_day`, `….last_day` | string | the days it touches, `YYYY-MM-DD`, in the time of the frame |
| `….calendar` | integer | its place in `calendars` |

## Display

- The card shows the next appointments with their day above them. If not all of today fit, a line at
  the bottom counts the others. A calendar that cannot be read is named there. One that was only not
  reached is named once its appointments are a day old or none are left. So "no appointments"
  stands only where every calendar was read in full.
- The large view adds end, place and the calendar, on further pages where needed.
- What is over disappears by itself, without a fetch. Nothing moves.

## Tests

`./check-plugin appointments` runs everything and takes pictures. `tests/data/` holds invented
appointments.
