// The groups of "Widgets" in the style of an app store: "Für dein Land: ‹Land›",
// one group per category of the worldwide ones, and "Andere Länder", which folds. A row holds
// tile, name, summary, tag and its pill. The row leads to the page of the plugin, the pill stands
// beside it as a button of its own.
import { count } from "./formats.js";
import { drawing, icon } from "./icons.js";
import { group, isolated, pill, pluginTile } from "./parts.js";
import { h } from "./render.js";
import { T } from "./texts.js";
import { standing } from "./widget_filter.js";
import { tagOf } from "./widget_tags.js";

const PLUGIN_PREFIX = "p:";
const CATEGORY_ORDER = ["time_weather", "news_money", "home", "other"];
const ABROAD_ID = "widgets-abroad";

// A category the page does not know counts as "other".
const categoryOf = entry => (CATEGORY_ORDER.indexOf(entry.category) >= 0 ? entry.category : "other");
const hrefOf = (app, entry) => app.href("widgets", PLUGIN_PREFIX + entry.id);

export function tileOf(entry) {
  return entry.icon ? pluginTile(entry.icon.color, drawing(entry.icon.path)) : pluginTile(null, icon("neutral"));
}

// The pill: "Hinzufügen" switches on, "Aktiv", "Einrichten" and "Gestört" lead to the page of
// the plugin, "Nicht hier" only says so. The focus stays on it when its text changes.
function pillOf(app, entry, { added }) {
  const kind = standing(app, entry);
  const text = T.widgetPills[kind];
  if (kind === "elsewhere") return pill({ kind, text });
  if (kind === "add") return pill({ kind, text, label: T.widgetAdd({ name: entry.name }), onclick: () => added(entry) });
  const open = () => (location.hash = hrefOf(app, entry));
  return pill({ kind, text, label: T.widgetOpen({ name: entry.name, standing: text }), onclick: open });
}

function rowOf(app, entry, actions) {
  const tag = tagOf(entry);
  const name = h(
    "span",
    { class: "row-name" },
    isolated(entry.name),
    entry.summary ? h("span", { class: "row-subtitle" }, isolated(entry.summary)) : null,
    tag ? h("span", { class: "widget-tag" }, isolated(tag)) : null,
  );
  const link = h("a", { class: "row", href: hrefOf(app, entry) }, tileOf(entry), h("span", { class: "row-main" }, name));
  const elsewhere = entry.availability === "elsewhere";
  return h("div", { key: entry.id, class: elsewhere ? "widget-row is-elsewhere" : "widget-row" }, link, pillOf(app, entry, actions));
}

const titled = (key, title, entries, rows) =>
  entries.length === 0 ? null : [h("h2", { key: `${key}-heading`, class: "heading" }, title), group({ key, tiles: true }, rows)];

// "Für dein Land: ‹Land›" with the plugins made for the country of the frame, then the worldwide
// ones by category, in the order of the frame within each group.
export function hereGroups(app, entries, actions) {
  const local = entries.filter(entry => entry.availability === "local");
  const rows = list => list.map(entry => rowOf(app, entry, actions));
  const parts = [titled("local", T.widgetsForCountry({ country: app.state.context.country_name }), local, rows(local))];
  for (const category of CATEGORY_ORDER) {
    const own = entries.filter(entry => entry.availability !== "local" && categoryOf(entry) === category);
    parts.push(titled(category, T.widgetCategories[category], own, rows(own)));
  }
  return parts;
}

// "Andere Länder": its heading is a button that opens and closes it. Searching, it names the
// hits ("2 in anderen Ländern"). `open`: whether its rows are shown.
export function abroadGroup(app, entries, { open, searching, toggle, actions }) {
  if (entries.length === 0) return null;
  const title = searching ? T.widgetsAbroadHits({ count: entries.length }) : T.widgetsAbroad;
  const fold = h(
    "button",
    { type: "button", class: open ? "fold is-open" : "fold", "aria-expanded": String(open), "aria-controls": ABROAD_ID, onclick: toggle },
    h("span", { class: "fold-title" }, title),
    searching ? null : h("span", { class: "fold-count" }, count(entries.length)),
    icon("chevron", "chevron"),
  );
  const rows = open ? entries.map(entry => rowOf(app, entry, actions)) : [];
  return [
    h("h2", { key: "abroad-heading", class: "heading has-fold" }, fold),
    h("div", { key: "abroad", id: ABROAD_ID, class: "fold-body", hidden: !open }, group({ tiles: true }, rows)),
  ];
}
