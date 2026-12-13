// The page of one plugin: its top with tile, name, category and main button, the sentence about
// it, where it runs (widget_where.js, all from the state), then what its description makes of it
// (`describe`): its state where something is missing or broken, the row to the links of what it
// shows (plugin_links.js) if it offers them, the place of the frame if the plugin uses it, what
// the user allows it, one part per setting. Like the tablet
// (display/qml/app/settings/PluginPage.qml), except for the links, which the tablet cannot open,
// and the sentence about a plugin whose content stays on the frame: only a surface on another
// device needs it.
import { group, heading, note, row, status, switchRow } from "../parts.js";
import { h } from "../render.js";
import { DESCRIPTION_FAULT, removeRow, SETTINGS_ANCHOR, whereBlock, widgetHead } from "../widget_where.js";
import { pluginOf, settingPart } from "../plugin_setting.js";
import { count } from "../formats.js";
import { localized, T } from "../texts.js";
import choice from "./choice.js";
import date from "./date.js";
import listEntry from "./list_entry.js";
import pluginLinks, { currentLinks } from "./plugin_links.js";
import search from "./search.js";
import textEntry from "./text_entry.js";

const FRAME_PLACE = "frame-place";
const LINKS = "links";
const SETTING_PREFIX = "s:";
// What the user can allow a plugin, in the order of the page (`allow` of the state names
// those the plugin asks for).
const PERMISSIONS = ["photos", "current_photo", "attention", "slideshow"];
// After the key of a `list` setting: which entry the page is for (its place from 0, or "new").
const ENTRY_MARK = ":";
const ENTRY = /^(0|[1-9][0-9]?|new)$/;
// The page a setting leads to, by its type. The other types are edited on the page of the
// plugin. A list has no page of its own, only one per entry (`s:<key>:<place>`, `s:<key>:new`).
const SETTING_PAGES = { choice, text: textEntry, secret: textEntry, place: search, search, date };

// Stands in for the page of a setting until the description of the plugin has arrived.
const waiting = {
  title: () => "",
  view: app => {
    app.descriptions.sync();
    return [status({ waiting: true })];
  },
};

// That the description and with it the settings could not be loaded. It takes the focus from
// "Jetzt einrichten".
function notDescribed(app, entry, described) {
  if (described !== null || !app.descriptions.problem(entry.id)) return null;
  return h("p", { key: DESCRIPTION_FAULT, id: DESCRIPTION_FAULT, class: "note is-failed", role: "alert", tabindex: "-1" }, T.widgetNotDescribed);
}

// What stands below the main button where something is wrong.
function remark(app, entry, described, on) {
  if (entry.status === "error") return note(T.pluginFaults[entry.fault === "display" ? entry.display_failure : entry.fault] || T.widgetFaultyHint, { failed: true });
  const missing = on && entry.status === "setup" ? note(entry.message || T.pluginNeedsSetup({ name: entry.name }), { failed: true }) : null;
  return [missing, notDescribed(app, entry, described)];
}

function framePlace(app, id) {
  const place = app.state.context.place;
  return [
    group({ key: FRAME_PLACE }, row({ title: T.framePlace, value: place ? place.name : T.notSet, href: app.href("widgets", `p:${id}`, FRAME_PLACE), chevron: true })),
    note(T.framePlaceHint),
  ];
}

// While the plugin is on and offers links to what it shows: a row to them, with their number.
function linksRow(app, entry) {
  const links = currentLinks(app, entry);
  if (links === null) return null;
  const href = app.href("widgets", `p:${entry.id}`, LINKS);
  return group({ key: LINKS }, row({ title: T.pluginLinks, value: count(links.length), href, chevron: true }));
}

function permissions(app, entry) {
  const rows = PERMISSIONS.filter(name => name in entry.allow).map(name =>
    switchRow({
      key: name,
      title: T.permissionTitles[name],
      subtitle: T.permissionHints[name],
      on: app.edits.pluginAllowed(entry, name),
      onchange: allowed => app.edits.allowPlugin(entry.id, name, allowed),
    }),
  );
  return rows.length > 0 ? [heading(T.pluginMay), group({ key: "allow" }, rows)] : null;
}

// What the description adds: a condition of its use, read before the plugin is switched on and
// while it is, and the sentence about content that stays on the frame.
function notices(app, entry, described) {
  return [note(described === null ? "" : localized(described.notice || {}, app.language)), note(entry.local_only ? T.pluginLocalOnly : "")];
}

function view(app, { id }) {
  app.descriptions.sync();
  const entry = pluginOf(app, id);
  const described = app.descriptions.described(id);
  const on = app.edits.pluginEnabled(entry);
  // A plugin that does not run here gets no settings: it could not be switched on and would stay
  // without data. The service keeps what was set.
  const shown = on && described !== null && entry.availability !== "elsewhere";
  const linkOf = spec => which => app.href("widgets", `p:${id}`, SETTING_PREFIX + spec.key + (which === undefined ? "" : ENTRY_MARK + which));
  return [
    widgetHead(app, entry),
    remark(app, entry, described, on),
    entry.summary ? h("p", { key: "summary", class: "widget-summary" }, entry.summary) : null,
    notices(app, entry, described),
    whereBlock(app, entry),
    on ? linksRow(app, entry) : null,
    shown ? h("div", { key: SETTINGS_ANCHOR, id: SETTINGS_ANCHOR }) : null,
    shown && described.uses.includes("place") ? framePlace(app, id) : null,
    shown ? permissions(app, entry) : null,
    shown ? described.settings.map(spec => settingPart(app, entry, spec, linkOf(spec))) : null,
    removeRow(app, entry),
  ];
}

function child(app, name, { id }) {
  if (name === FRAME_PLACE) return { page: search, params: {} };
  // Also while the plugin offers none just now: the page says so (switched off on the frame).
  if (name === LINKS) return { page: pluginLinks, params: { id } };
  if (!name.startsWith(SETTING_PREFIX)) return null;
  const described = app.descriptions.described(id);
  if (described === null) return app.descriptions.problem(id) ? null : { page: waiting, params: {} };
  const [key, which] = name.slice(SETTING_PREFIX.length).split(ENTRY_MARK);
  const spec = described.settings.find(candidate => candidate.key === key);
  if (spec && spec.type === "list") return ENTRY.test(which || "") ? { page: listEntry, params: { id, spec, which } } : null;
  const page = spec && which === undefined ? SETTING_PAGES[spec.type] : null;
  return page ? { page, params: { id, spec } } : null;
}

export default {
  title: (app, { id }) => (pluginOf(app, id) || { name: "" }).name,
  view,
  child,
};
