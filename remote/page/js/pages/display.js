// Section "Anzeige & Helligkeit": brightness, night rest, rotation.
import { group, heading, note, row, slider, sliderEndIcon, switchRow } from "../parts.js";
import { T } from "../texts.js";
import { timeRow } from "./time_row.js";

const BRIGHTNESS = { min: 5, max: 100, step: 5 };
const QUARTER_TURN = 90;
const FULL_TURN = 360;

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
      night ? timeRow(app, { key: "night_from", title: T.nightFrom, stored: () => app.state.device.night_rest.from }) : null,
      night ? timeRow(app, { key: "night_until", title: T.nightUntil, stored: () => app.state.device.night_rest.until }) : null,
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
