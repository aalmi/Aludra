// Section "Anzeige & Helligkeit": brightness, night rest, rotation.
import { clock } from "../formats.js";
import { twoDigits } from "../frame_time.js";
import { group, heading, note, row, slider, sliderEndIcon, stepper, stepperValue, switchRow } from "../parts.js";
import { T } from "../texts.js";

const BRIGHTNESS = { min: 5, max: 100, step: 5 };
const NIGHT_STEP_MINUTES = 30;
const DAY_MINUTES = 24 * 60;
const QUARTER_TURN = 90;
const FULL_TURN = 360;
const NIGHT_KEYS = { from: "night_from", until: "night_until" };

// "23:00 Uhr": a time of the night rest ("23:00") as the language writes it.
function timeOfDay(time) {
  const [hour, minute] = time.split(":").map(Number);
  return T.timeOfDay({ time: clock({ hour, minute }) });
}

// "23:00" half an hour earlier or later. Runs over midnight.
function shifted(time, direction) {
  const [hours, minutes] = time.split(":").map(Number);
  const total = (hours * 60 + minutes + direction * NIGHT_STEP_MINUTES + DAY_MINUTES) % DAY_MINUTES;
  return `${twoDigits(Math.floor(total / 60))}:${twoDigits(total % 60)}`;
}

function nightTime(app, end, title) {
  const key = NIGHT_KEYS[end];
  const now = () => app.edits.coreValue(key, app.state.device.night_rest[end]);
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

function brightness(app) {
  const { device } = app.state;
  if (!device.brightness_adjustable) return [];
  const value = app.edits.coreValue("brightness", device.brightness);
  return [
    heading(T.brightness),
    group(
      { key: "brightness" },
      slider({
        label: T.brightness,
        ...BRIGHTNESS,
        value,
        spoken: T.percent({ value }),
        oninput: percent => app.edits.change({ brightness: percent }),
        start: sliderEndIcon("sunSmall", true),
        end: sliderEndIcon("sunLarge", false),
      }),
    ),
  ];
}

function view(app) {
  const { edits } = app;
  const { device } = app.state;
  const night = edits.coreValue("night_enabled", device.night_rest.enabled);
  const rotation = edits.coreValue("rotation", device.rotation);
  // Read when tapped: a second tap turns on from where the first one got to.
  const turn = () => edits.change({ rotation: (edits.coreValue("rotation", app.state.device.rotation) + QUARTER_TURN) % FULL_TURN }, true);
  return [
    brightness(app),
    group(
      { key: "night" },
      switchRow({ title: T.nightRest, on: night, onchange: on => edits.change({ night_enabled: on }) }),
      night ? nightTime(app, "from", T.nightFrom) : null,
      night ? nightTime(app, "until", T.nightUntil) : null,
    ),
    note(T.nightHint),
    group({ key: "rotation" }, row({ title: T.rotateScreen, value: T.degrees({ value: rotation }), onclick: turn })),
    note(T.rotateHint),
  ];
}

export default {
  name: "display",
  title: () => T.sectionDisplay,
  view,
};
