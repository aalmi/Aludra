// Rows that set a moment part by part (hour, minute, day, month, year), each with a stepper in
// steps of one that runs around at its end. A shorter month takes the day along. The one place
// for this: "Datum und Uhrzeit", the page of a `date` setting and a day among the fields of a
// list entry use it (display/qml/app/settings/MomentRows.qml).
import { digits, monthName, twoDigits } from "./formats.js";
import { dayParts, daysInMonth } from "./frame_time.js";
import { row, stepper, stepperValue } from "./parts.js";
import { T } from "./texts.js";

// The years a `date` setting may name (the service checks the same).
const DAY_YEARS = { first: 1900, last: 2199 };
// A moment without a year is a day of any year: its February has 29 days.
const LEAP_YEAR = 2000;

const daysOf = moment => daysInMonth(moment.year === undefined ? LEAP_YEAR : moment.year, moment.month);

function limits(moment, part, years) {
  if (part === "hour") return [0, 23];
  if (part === "minute") return [0, 59];
  if (part === "day") return [1, daysOf(moment)];
  return part === "month" ? [1, 12] : [years.first, years.last];
}

// The moment after one step of a part. Beyond its last value the part starts again at the first.
export function stepped(moment, part, direction, years = DAY_YEARS) {
  const [lowest, highest] = limits(moment, part, years);
  const span = highest - lowest + 1;
  const next = { ...moment, [part]: lowest + ((moment[part] - lowest + direction + span) % span) };
  // A month with fewer days: the day stays inside it.
  next.day = Math.min(next.day, daysOf(next));
  return next;
}

function shown(moment, part) {
  if (part === "month") return monthName(moment.month);
  return part === "year" || part === "day" ? digits(moment[part]) : twoDigits(moment[part]);
}

const titleOf = part => ({ hour: T.hour, minute: T.minute, day: T.day, month: T.month, year: T.year })[part];

// The rows for `parts` ("hour", "minute", "day", "month", "year") of `moment` (numbers, month
// from 1). `onstep(next)` gets the moment after a step.
export function momentRows({ moment, parts, years = DAY_YEARS, onstep }) {
  const step = (part, direction) => () => onstep(stepped(moment, part, direction, years));
  return parts.map(part =>
    row({
      key: part,
      title: titleOf(part),
      trailing: [
        stepperValue(shown(moment, part), part === "month"),
        stepper({
          label: titleOf(part),
          less: { glyph: T.glyphLess, label: T.stepBack({ name: titleOf(part) }), step: step(part, -1) },
          more: { glyph: T.glyphMore, label: T.stepForward({ name: titleOf(part) }), step: step(part, +1) },
        }),
      ],
    }),
  );
}

export const dayPartsShown = withYear => (withYear ? ["day", "month", "year"] : ["day", "month"]);

// The parts of a day as a `date` setting stores it, or of `today` ({year, month, day}) where
// it is not set. With a year (within the limits) only if `withYear`.
export function dayFrom(value, withYear, today) {
  const parts = dayParts(value) || today;
  const day = { month: parts.month, day: parts.day };
  if (withYear) day.year = Math.max(DAY_YEARS.first, Math.min(DAY_YEARS.last, parts.year === undefined ? today.year : parts.year));
  return day;
}
