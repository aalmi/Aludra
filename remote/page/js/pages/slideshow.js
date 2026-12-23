// Section "Diashow": how long a photo stays and how it is shown.
import { group, note, row, slider, sliderEndText, switchRow } from "../parts.js";
import { T } from "../texts.js";
import placeNames, { lookedUp } from "./place_names.js";
import { timeRow } from "./time_row.js";

// The ten steps of the slider, in seconds.
const DURATIONS = [5, 10, 15, 30, 60, 120, 300, 600, 1800, 3600];

// The step closest to a duration (the frame may hold any number of seconds).
function stepOf(seconds) {
  let closest = 0;
  DURATIONS.forEach((duration, index) => {
    if (Math.abs(duration - seconds) < Math.abs(DURATIONS[closest] - seconds)) closest = index;
  });
  return closest;
}

// "10 Sekunden", "1 Minute", "1 Stunde".
function durationText(seconds) {
  const said = T.durations;
  if (seconds < 60) return said.seconds({ count: seconds });
  if (seconds < 3600) return said.minutes({ count: Math.round(seconds / 60) });
  return said.hours({ count: Math.round(seconds / 3600) });
}

// The photos on the whole screen: the switch, and what counts only with it.
function fullscreen(app, flag) {
  const { edits } = app;
  const stored = app.state.slideshow;
  const whole = edits.coreValue("fullscreen", stored.fullscreen);
  const scheduled = whole && edits.coreValue("fullscreen_schedule", stored.fullscreen_schedule.enabled);
  const time = (end, title) => timeRow(app, { key: `fullscreen_${end}`, title, stored: () => app.state.slideshow.fullscreen_schedule[end] });
  return [
    group(
      null,
      flag("fullscreen", T.fullscreen),
      whole && flag("fullscreen_zoom", T.fullscreenZoom),
      whole && flag("fullscreen_clock", T.fullscreenClock),
      whole && switchRow({ title: T.fullscreenSchedule, on: scheduled, onchange: on => edits.change({ fullscreen_schedule: on }) }),
      scheduled && time("from", T.nightFrom),
      scheduled && time("until", T.nightUntil),
    ),
    note(scheduled ? T.fullscreenScheduleHint : T.fullscreenHint),
  ];
}

function view(app) {
  const { edits } = app;
  const stored = app.state.slideshow;
  const seconds = edits.coreValue("interval_s", stored.interval_s);
  const flag = (key, title) => switchRow({ title, on: edits.coreValue(key, stored[key]), onchange: on => edits.change({ [key]: on }) });
  const fill = edits.coreValue("fit", stored.fit) === "cover";
  return [
    group(
      null,
      row({ title: T.durationPerPhoto, value: durationText(seconds) }),
      slider({
        label: T.durationPerPhoto,
        min: 0,
        max: DURATIONS.length - 1,
        step: 1,
        value: stepOf(seconds),
        spoken: durationText(seconds),
        oninput: step => edits.change({ interval_s: DURATIONS[step] }),
        start: sliderEndText(T.durationShortest({ seconds: DURATIONS[0] })),
        end: sliderEndText(T.durationLongest({ hours: DURATIONS[DURATIONS.length - 1] / 3600 })),
      }),
    ),
    group(null, flag("shuffle", T.shuffle), flag("transition", T.crossfade)),
    fullscreen(app, flag),
    group(null, switchRow({ title: T.fillScreen, on: fill, onchange: on => edits.change({ fit: on ? "cover" : "contain" }) })),
    note(T.fillScreenHint),
    group(null, flag("caption", T.showCaption)),
    note(T.showCaptionHint),
    group({ key: "place-names" }, row({ title: T.placeNames, value: lookedUp(app) ? T.on : T.off, href: app.href("slideshow", "place-names"), chevron: true })),
  ];
}

export default {
  name: "slideshow",
  title: () => T.sectionSlideshow,
  view,
  child: (app, name) => (name === "place-names" ? { page: placeNames, params: {} } : null),
};
