// Section "Allgemein": what the device says about itself, the software
// updates, date and time, the country, the diagnosis report, restarting and switching off.
import { post } from "../api.js";
import { softwareDate } from "../formats.js";
import { frameMoment, frameNow, momentText } from "../frame_time.js";
import { chosenCountry, countryName } from "../country_list.js";
import { group, note, row, storageText } from "../parts.js";
import { T } from "../texts.js";
import { TIMING } from "../timing.js";
import licences from "./about.js";
import country from "./country.js";
import dateTime from "./date_time.js";
import language, { languageNow, ownName } from "./language.js";
import softwareUpdate from "./update.js";

const DEVICE = "/api/v2/device";
// `reportAsked`: the report was asked for from this page. Only then its result is told here.
const local = { reportAsked: false, clockTimer: 0 };

const pause = duration => new Promise(resolve => setTimeout(resolve, duration));

function writeReport(app) {
  return app.run("diagnosis", async () => {
    local.reportAsked = true;
    await post(DEVICE, { action: "diagnosis" });
    await app.connection.refresh();
  });
}

function reportNote(app) {
  const stage = app.state.device.diagnosis;
  if (stage === "running" || app.busy("diagnosis")) return note(T.diagnosisRunning, { live: true });
  if (!local.reportAsked || stage === null) return note(T.diagnosisHint);
  return stage === "written" ? note(T.diagnosisWritten, { live: true }) : note(T.diagnosisFailed, { failed: true });
}

// After a restart was confirmed: the box stays until the frame was gone and answers again.
// Also after "Jetzt" of the software update (update.js).
export async function awaitReturn(app) {
  const deadline = Date.now() + TIMING.restartLimit;
  let gone = false;
  while (Date.now() < deadline && !(gone && app.connection.answering)) {
    await pause(TIMING.pollWithoutStream);
    await app.connection.refresh();
    gone = gone || !app.connection.answering;
  }
  app.overlay.close();
}

function restart(app) {
  return app.run("leave", async () => {
    if (!(await app.overlay.ask({ title: T.restartTitle, text: T.restartText, confirm: T.restart }))) return;
    await post(DEVICE, { action: "restart" });
    app.overlay.announce(T.restarting);
    await awaitReturn(app);
  });
}

function shutdown(app) {
  return app.run("leave", async () => {
    if (!(await app.overlay.ask({ title: T.shutdownTitle, text: T.shutdownText, confirm: T.shutdown }))) return;
    await post(DEVICE, { action: "shutdown" });
    app.overlay.announce(T.shuttingDown);
    await pause(TIMING.shutdownMessage);
    app.overlay.close();
  });
}

function about(app) {
  const { wifi, battery, storage, software, last_start: last } = app.state.device;
  return [
    group(
      { key: "about" },
      row({ title: T.addressInWifi, value: wifi.address ? `http://${wifi.address}` : T.notConnected }),
      battery ? row({ title: T.battery, value: T.batteryLevel[battery.charging ? "charging" : "notCharging"]({ percent: battery.percent }) }) : null,
      row({ title: T.freeSpace, value: storageText(storage.free_mb) }),
      software ? row({ title: T.softwareVersion, value: softwareDate(software) }) : null,
      last ? row({ title: T.lastStart, subtitle: T.previousEnds[last.previous_end] || "", value: momentText(frameMoment(app, last.at)) }) : null,
    ),
    note(T.addressHint),
  ];
}

// The language of the frame by its own name. A frame that names none (an older service) has no row.
function languageGroup(app) {
  if (!app.state.language) return null;
  const now = languageNow(app);
  return group({ key: "language" }, row({ title: T.language, value: now ? ownName(now) : null, href: app.href("general", "language"), chevron: true }));
}

// The country of the frame by its name. A frame that names none (an older service) has no row.
function countryGroup(app) {
  if (typeof app.state.context.country_name !== "string") return null;
  const value = countryName(app, chosenCountry(app));
  return group({ key: "country" }, row({ title: T.country, value, href: app.href("general", "country"), chevron: true }));
}

function view(app) {
  const { device } = app.state;
  const reporting = device.diagnosis === "running" || app.busy("diagnosis");
  const clock = { title: T.dateAndTime, subtitle: device.clock_synchronised ? T.clockAutomatic : "", value: momentText(frameNow(app)) };
  const update = device.update || {};
  const ready = update.waiting ? T.update.ready : update.available ? T.update.offered : update.version;
  return [
    about(app),
    languageGroup(app),
    group({ key: "update" }, row({ title: T.softwareUpdate, value: ready || null, href: app.href("general", "update"), chevron: true })),
    group({ key: "clock" }, row({ ...clock, href: app.href("general", "date-time"), chevron: true })),
    countryGroup(app),
    group({ key: "diagnosis" }, row({ title: T.writeDiagnosis, kind: "action", off: reporting, onclick: () => writeReport(app) })),
    reportNote(app),
    group({ key: "licences" }, row({ title: T.about, href: app.href("general", "about"), chevron: true })),
    group(
      { key: "leave" },
      row({ title: T.restart, kind: "action", onclick: () => restart(app) }),
      row({ title: T.shutdown, kind: "destructive", onclick: () => shutdown(app) }),
    ),
  ];
}

export default {
  name: "general",
  title: () => T.sectionGeneral,
  // The clock of the frame goes on while the page is shown.
  enter: app => {
    local.reportAsked = false;
    local.clockTimer = setInterval(app.render, TIMING.clockTick);
  },
  leave: () => clearInterval(local.clockTimer),
  view,
  child: (app, name) => {
    const pages = {
      "date-time": dateTime,
      about: licences,
      update: softwareUpdate,
      language: app.state.language ? language : null,
      country: typeof app.state.context.country_name === "string" ? country : null,
    };
    return pages[name] ? { page: pages[name], params: {} } : null;
  },
};
