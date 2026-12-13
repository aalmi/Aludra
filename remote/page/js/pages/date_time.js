// "Datum und Uhrzeit": the time zone of the frame (time_zone.js), and
// setting its clock by hand, part by part (moment_rows.js). Sent as the time the frame's own clock
// should show (`POST /api/v2/clock`).
import { post } from "../api.js";
import { frameNow, twoDigits } from "../frame_time.js";
import { momentRows } from "../moment_rows.js";
import { group, note, primaryButton, row } from "../parts.js";
import { T } from "../texts.js";
import timeZone, { zonePlace } from "./time_zone.js";

const YEARS = { first: 2025, last: 2099 };
// The moment being set: {year, month, day, hour, minute}, and the one the page started with.
let moment = null;
let entered = null;
let problem = "";

function apply(app) {
  const here = app.here();
  return app.run("set-clock", async () => {
    const two = twoDigits;
    const local = `${moment.year}-${two(moment.month)}-${two(moment.day)}T${two(moment.hour)}:${two(moment.minute)}`;
    problem = "";
    try {
      await post("/api/v2/clock", { local });
    } catch (error) {
      // Stands above the button, where the user can change the values.
      problem = error.message;
      return;
    }
    // The time of the frame is not part of the revision of its state: a question with `since`
    // would be answered "unchanged", and the page would go on with the old time.
    await app.connection.refresh({ whole: true });
    app.backFrom(here);
  });
}

function enter(app) {
  const now = frameNow(app);
  moment = { ...now, year: Math.max(YEARS.first, Math.min(YEARS.last, now.year)) };
  entered = moment;
  problem = "";
}

function view(app) {
  const onstep = next => {
    moment = next;
    app.render();
  };
  const zone = app.edits.coreValue("time_zone", app.state.device.time_zone || "");
  return [
    group({ key: "zone" }, row({ title: T.timeZone, value: zonePlace(zone), href: app.href("general", "date-time", "time-zone"), chevron: true })),
    group({ key: "time" }, momentRows({ moment, parts: ["hour", "minute"], onstep })),
    group({ key: "date" }, momentRows({ moment, parts: ["day", "month", "year"], years: YEARS, onstep })),
    note(app.state.device.wifi.connected ? T.clockHintWithWifi : T.clockHintWithoutWifi),
    note(problem, { failed: true }),
    primaryButton({ text: T.apply, off: app.busy("set-clock"), onclick: () => apply(app) }),
  ];
}

export default {
  title: () => T.dateAndTime,
  enter,
  // A time stepped to and not sent yet is not lost to a reload of the page.
  unsaved: () => moment !== entered,
  view,
  child: (app, name) => (name === "time-zone" ? { page: timeZone, params: { region: "" } } : null),
};
