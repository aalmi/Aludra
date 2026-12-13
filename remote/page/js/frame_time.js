// Date and time as the frame shows them: the page may run in another time zone than the frame,
// so it reckons with the offset the service names (`time.offset_s`), not with its own clock.
import { clock, shortDate } from "./formats.js";
import { T } from "./texts.js";

const MILLISECONDS = 1000;

// The moment `seconds` (Unix time) on the frame's clock: {year, month, day, hour, minute}.
// The offset is today's: a moment in the other half of the year is an hour off.
export function frameMoment(app, seconds) {
  const shifted = new Date((seconds + app.state.time.offset_s) * MILLISECONDS);
  return {
    year: shifted.getUTCFullYear(),
    month: shifted.getUTCMonth() + 1,
    day: shifted.getUTCDate(),
    hour: shifted.getUTCHours(),
    minute: shifted.getUTCMinutes(),
  };
}

// The frame's clock now in Unix seconds: the time of the last state plus what has passed since.
export function frameSeconds(app) {
  const passed = (Date.now() - app.connection.stateAt) / MILLISECONDS;
  return app.state.time.now + Math.max(0, Math.round(passed));
}

// What the frame's clock shows now.
export const frameNow = app => frameMoment(app, frameSeconds(app));

// Two digits of a value the service reads ("07"): always ASCII, whatever the language.
export const twoDigits = value => String(value).padStart(2, "0");

// "06.05.2024, 14:05 Uhr": a moment in the words of the language.
export const momentText = moment => T.dateAndClock({ date: shortDate(moment), time: clock(moment) });

export function daysInMonth(year, month) {
  return new Date(Date.UTC(year, month, 0)).getUTCDate();
}

// The parts of a day as a `date` setting of a plugin stores it: "2027-12-24" gives {year, month,
// day}, "12-24" (a day without a year) {month, day}. Anything else gives null, also "" (not
// set). The same as on the tablet (display/qml/Frame/Texts.qml, dateParts).
export function dayParts(value) {
  const found = /^(?:(\d{4})-)?(\d{2})-(\d{2})$/.exec(typeof value === "string" ? value : "");
  if (!found) return null;
  const parts = { month: Number(found[2]), day: Number(found[3]) };
  if (found[1] !== undefined) parts.year = Number(found[1]);
  return parts;
}

// The other way round: {year, month, day} gives "2027-12-24", {month, day} gives "12-24".
export const dayValue = parts => `${parts.year === undefined ? "" : `${parts.year}-`}${twoDigits(parts.month)}-${twoDigits(parts.day)}`;
