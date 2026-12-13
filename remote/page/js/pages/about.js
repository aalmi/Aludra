// "Lizenzen und Quellen", below "Allgemein": what the frame is made of and where its data come
// from. Everything shown is what the service answers (`GET /api/v2/about`), the same as on the
// tablet (display/qml/app/settings/AboutPage.qml). Here a row with an address is a link.
import { get } from "../api.js";
import { group, heading, note, row, status } from "../parts.js";
import { T } from "../texts.js";

// `groups`: as the service lists them, null until they are there.
const local = { groups: null, problem: "" };

async function load(app) {
  try {
    const answer = await get("/api/v2/about");
    local.groups = Array.isArray(answer.groups) ? answer.groups.filter(entry => entry && Array.isArray(entry.rows)) : [];
  } catch (error) {
    // Shown in place of the groups.
    local.problem = error.message;
  }
  app.render();
}

function enter(app) {
  local.groups = null;
  local.problem = "";
  load(app);
}

const partRow = (entry, index) => row({ key: String(index), title: entry.title, subtitle: entry.text, href: entry.url, external: true, chevron: Boolean(entry.url) });

function view() {
  if (local.groups === null) return [local.problem ? status({ text: local.problem, failed: true }) : status({ text: T.aboutLoading, waiting: true })];
  return local.groups.map(entry => [heading(entry.title), group({ key: entry.title }, entry.rows.map(partRow)), note(entry.note)]);
}

export default {
  title: () => T.about,
  enter,
  view,
};
