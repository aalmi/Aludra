// A row with a time of the day and its stepper: half an hour earlier or later with each tap.
import { clock } from "../formats.js";
import { twoDigits } from "../frame_time.js";
import { row, stepper, stepperValue } from "../parts.js";
import { T } from "../texts.js";

const STEP_MINUTES = 30;
const DAY_MINUTES = 24 * 60;

// "23:00 Uhr": a time ("23:00") as the language writes it.
function timeOfDay(time) {
  const [hour, minute] = time.split(":").map(Number);
  return T.timeOfDay({ time: clock({ hour, minute }) });
}

// "23:00" half an hour earlier or later. Runs over midnight.
function shifted(time, direction) {
  const [hours, minutes] = time.split(":").map(Number);
  const total = (hours * 60 + minutes + direction * STEP_MINUTES + DAY_MINUTES) % DAY_MINUTES;
  return `${twoDigits(Math.floor(total / 60))}:${twoDigits(total % 60)}`;
}

// `key`: the core setting. `stored`: reads its value from the state, at the time of the tap.
export function timeRow(app, { key, title, stored }) {
  const now = () => app.edits.coreValue(key, stored());
  const step = direction => () => app.edits.change({ [key]: shifted(now(), direction) });
  return row({
    key,
    title,
    trailing: [
      stepperValue(timeOfDay(now())),
      stepper({
        label: title,
        less: { glyph: T.glyphLess, label: T.halfHourEarlier, step: step(-1) },
        more: { glyph: T.glyphMore, label: T.halfHourLater, step: step(+1) },
      }),
    ],
  });
}
