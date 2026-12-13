// Section "Widgets" in the style of an app store: a search field, the chips, the plugins that run
// here by group, "Andere Länder" folded, the plugins switched off by a change of country or place,
// and where the widgets stand. Everything comes from the state: where a plugin runs
// (`availability`), its tile, summary, category and tag. No plugin is known by name here.
import { chips, filterField, group, note, row, segments, status, textButton } from "../parts.js";
import { h } from "../render.js";
import { T } from "../texts.js";
import { abroadGroup, hereGroups } from "../widget_list.js";
import { listText } from "../widget_tags.js";
import { CHIPS, filtered } from "../widget_filter.js";
import mainArea from "./main_area.js";
import order from "./order.js";
import plugin from "./plugin.js";

const PLUGIN_PREFIX = "p:";

// What the page holds while it is open, not stored anywhere: the text typed, the chip, and
// whether the user opened or closed "Andere Länder" by hand (null: not touched), once for the
// list at rest and once for hits, which start open again with every new search or chip.
const FRESH = { text: "", chip: "all", rest: null, hits: null };
const local = Object.assign({}, FRESH);

function mainName(app) {
  const chosen = app.edits.coreValue("main", app.state.layout.main);
  const entry = app.state.plugins.find(candidate => candidate.id === chosen);
  return entry ? entry.name : T.sectionPhotos;
}

function arrangement(app) {
  const sides = [
    { value: "left", label: T.left },
    { value: "right", label: T.right },
  ];
  const side = app.edits.coreValue("bar_side", app.state.layout.bar_side);
  return [
    h("h2", { key: "arrangement-heading", class: "heading" }, T.arrangement),
    group(
      { key: "arrangement" },
      row({ title: T.barSide, trailing: segments({ label: T.barSide, options: sides, value: side, onchoose: value => app.edits.change({ bar_side: value }) }) }),
      row({ title: T.mainArea, value: mainName(app), href: app.href("widgets", "main-area"), chevron: true }),
      row({ title: T.order, href: app.href("widgets", "order"), chevron: true }),
    ),
    note(T.arrangementHint),
  ];
}

// The rows of the page in the order of the document, to find the one that takes the focus.
const pageRows = () => [...document.querySelectorAll(".page .widget-row > a.row")];

// Switches a plugin on from its pill. Where its row goes away with that (under "Aus"), the focus
// goes to the row that takes its place, else to the search field: it must not fall out of the page.
function added(app, entry) {
  const before = pageRows().findIndex(link => link.parentNode.contains(document.activeElement));
  app.edits.enablePlugin(entry.id, true);
  setTimeout(() => {
    if (document.activeElement && document.activeElement !== document.body) return;
    const rows = pageRows();
    const next = rows[Math.min(Math.max(before, 0), rows.length - 1)] || document.querySelector(".page .search input");
    if (next) next.focus();
  }, 0);
}

// Whether "Andere Länder" holds hits: those of a search or of a chip ("Aktiv", "Einrichten")
// under which the group stays away except for its hits, which its head names.
const narrowed = found => found.searching || local.chip === "active" || local.chip === "setup";

// Whether "Andere Länder" stands open: as the user left it, otherwise open for hits only.
function abroadOpen(found) {
  if (!narrowed(found)) return local.rest === true;
  return local.hits === null ? true : local.hits;
}

// The field gets the focus once it is drawn empty: a field with the focus keeps what it shows.
function reset(app) {
  Object.assign(local, { text: "", chip: "all", hits: null });
  app.render();
  setTimeout(() => {
    const field = document.querySelector(".page .search input");
    if (field) field.focus();
  }, 0);
}

// Nothing left after search or chips: say so and offer to take both back.
function nothingFound(app) {
  return [status({ title: T.widgetsNothingFound }), h("div", { key: "reset", class: "status-action" }, textButton(T.widgetsReset, { onclick: () => reset(app) }))];
}

function typed(app, event) {
  const before = local.text.trim();
  local.text = event.target.value;
  // A new search opens the group for its hits, whatever the user did with it before.
  if (before === "" && local.text.trim() !== "") local.hits = null;
  app.render();
}

function controls(app, found, total) {
  const options = CHIPS.map(value => ({ value, label: T.widgetChips[value] }));
  const choose = value => {
    local.chip = value;
    local.hits = null;
    app.render();
  };
  return [
    filterField({ value: local.text, label: T.widgetSearchLabel, placeholder: T.widgetSearchPlaceholder, oninput: event => typed(app, event) }),
    chips({ label: T.widgetChipsLabel, options, value: local.chip, onchoose: choose }),
    h("p", { key: "hits", class: "spoken", "aria-live": "polite" }, found.filtering ? T.widgetHits({ count: total }) : ""),
  ];
}

// The plugins the service switched off when the country or the place changed, because they do
// not run there (`context.country_paused`): one sentence for each reason.
function pausedNotes(app) {
  const paused = Array.isArray(app.state.context.country_paused) ? app.state.context.country_paused : [];
  const names = reason => paused.filter(entry => entry.reason === reason).map(entry => entry.name);
  const country = names("country");
  const area = names("area");
  return [
    country.length ? note(T.widgetsPausedCountry({ count: country.length, names: listText(country), country: app.state.context.country_name })) : null,
    area.length ? note(T.widgetsPausedArea({ count: area.length, names: listText(area) })) : null,
  ];
}

function view(app) {
  const found = filtered(app, local.text, local.chip);
  const total = found.here.length + found.abroad.length;
  const open = abroadOpen(found);
  const toggle = () => {
    local[narrowed(found) ? "hits" : "rest"] = !open;
    app.render();
  };
  const actions = { added: entry => added(app, entry) };
  return [
    controls(app, found, total),
    total === 0 ? nothingFound(app) : null,
    hereGroups(app, found.here, actions),
    abroadGroup(app, found.abroad, { open, searching: narrowed(found), toggle, actions }),
    found.filtering ? null : pausedNotes(app),
    found.filtering ? null : arrangement(app),
  ];
}

function child(app, name) {
  if (name === "main-area") return { page: mainArea, params: {} };
  if (name === "order") return { page: order, params: {} };
  const id = name.startsWith(PLUGIN_PREFIX) ? name.slice(PLUGIN_PREFIX.length) : "";
  return app.state.plugins.some(entry => entry.id === id) ? { page: plugin, params: { id } } : null;
}

export default {
  name: "widgets",
  title: () => T.sectionWidgets,
  // Search, chip and the fold start anew when the section is opened, not when the user comes
  // back to it from the page of a plugin. Failed descriptions are asked for again then too.
  enter: (app, params, { back }) => {
    if (back) return;
    Object.assign(local, FRESH);
    app.descriptions.retry();
  },
  view,
  child,
};
