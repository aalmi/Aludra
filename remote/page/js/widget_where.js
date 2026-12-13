// The top of the page of a plugin and the block "Wo es läuft": large
// tile, name and category, the main button or, where the plugin does not run, the resting
// surface that says why, and below the countries, the frame, the content and the sources. All
// of it from the state (`availability`, `coverage`, `sources`), nothing worked out here.
import { group, heading, isolated, primaryButton, row } from "./parts.js";
import { h } from "./render.js";
import { T } from "./texts.js";
import { tileOf } from "./widget_list.js";
import { countriesText, listText } from "./widget_tags.js";

export const SETTINGS_ANCHOR = "widget-settings";
// The sentence that the settings could not be loaded, which "Jetzt einrichten" leads to then.
export const DESCRIPTION_FAULT = "widget-not-described";

const elsewhere = entry => entry.availability === "elsewhere";

// "Jetzt einrichten": the focus goes to the first setting below, which brings it into view.
// Without the description there are no settings: the description is asked for once more and
// the focus goes to the sentence that it could not be loaded, which is read out.
function toSettings(app) {
  const anchor = document.getElementById(SETTINGS_ANCHOR);
  if (!anchor) {
    app.descriptions.retry();
    app.descriptions.sync();
    const fault = document.getElementById(DESCRIPTION_FAULT);
    if (fault) fault.focus();
    return;
  }
  const after = element => Boolean(anchor.compareDocumentPosition(element) & Node.DOCUMENT_POSITION_FOLLOWING);
  const next = [...document.querySelectorAll(".page a, .page button, .page input")].find(after);
  if (next) next.focus();
}

// The surface in place of the main button where the plugin cannot be switched on here.
function resting(app, entry) {
  const text = entry.coverage && entry.coverage.misfit === "area" ? T.widgetOutsideArea : T.widgetNotAvailableIn({ country: app.state.context.country_name });
  return h("p", { key: "main", class: "resting" }, text);
}

// "Hinzufügen" (locked while the description is not valid), "Jetzt einrichten" or "Entfernen".
function mainAction(app, entry) {
  if (elsewhere(entry)) return resting(app, entry);
  const on = app.edits.pluginEnabled(entry);
  if (!on) return primaryButton({ text: T.widgetActions.add, off: entry.fault === "description", onclick: () => app.edits.enablePlugin(entry.id, true) });
  if (entry.status === "setup") return primaryButton({ text: T.widgetActions.setUp, onclick: () => toSettings(app) });
  return primaryButton({ text: T.widgetActions.remove, kind: "quiet", onclick: () => app.edits.enablePlugin(entry.id, false) });
}

export function widgetHead(app, entry) {
  const category = T.widgetCategories[entry.category] || T.widgetCategories.other;
  return [
    h(
      "div",
      { key: "head", class: "widget-head" },
      tileOf(entry),
      h("div", { class: "widget-head-text" }, h("p", { class: "widget-head-name" }, isolated(entry.name)), h("p", { class: "widget-head-category" }, category)),
    ),
    mainAction(app, entry),
  ];
}

// Below the settings of a plugin that is on but cannot do without the user: one that lacks a
// setting (its main button leads to the settings) and one that is on although it does not run
// here (switched on before the service paused such plugins). Both can be switched off here.
export function removeRow(app, entry) {
  const on = app.edits.pluginEnabled(entry);
  if (!on || !(entry.status === "setup" || elsewhere(entry))) return null;
  return group({ key: "remove" }, row({ kind: "destructive", title: T.widgetActions.remove, onclick: () => app.edits.enablePlugin(entry.id, false) }));
}

function frameText(app, coverage) {
  const country = app.state.context.country_name;
  if (coverage.fits) return T.widgetWhere.fits({ country });
  return coverage.misfit === "area" ? T.widgetWhere.outside({ country }) : T.widgetWhere.misfits({ country });
}

// "Wo es läuft": the countries, the frame (in the warning colour where it does not fit), the
// languages of the content or the restriction of the plugin, and its sources.
export function whereBlock(app, entry) {
  const coverage = entry.coverage;
  if (!coverage) return null;
  const content = coverage.languages.length > 0 ? listText(coverage.languages.map(language => language.name)) : coverage.note;
  const sources = entry.sources || [];
  return [
    heading(T.widgetWhere.title),
    group(
      { key: "where", class: "widget-where" },
      row({ key: "countries", title: T.widgetWhere.countries, value: countriesText(coverage) }),
      row({ key: "frame", title: T.widgetWhere.frame, value: frameText(app, coverage), kind: coverage.fits ? null : "misfit" }),
      content ? row({ key: "content", title: T.widgetWhere.content, value: content }) : null,
      sources.length > 0 ? row({ key: "sources", title: T.widgetWhere.sources({ count: sources.length }), value: listText(sources) }) : null,
    ),
  ];
}
