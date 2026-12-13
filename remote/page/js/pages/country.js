// "Land und Region", below "Allgemein": the countries for which there are
// widgets or sources of their own with a check mark at the one chosen (first, if it is none of
// them), then "Anderes Land",
// which leads to every country with a search field. A tap changes the country of the frame
// (`country`), after a question if widgets switched on do not run in the new one.
import { chosenCountry, confirmChange, countriesNow, countriesProblem, countryName, loadCountries } from "../country_list.js";
import { choiceGroup, choiceRow, filterField, group, note, row, status, textButton } from "../parts.js";
import { h } from "../render.js";
import { T } from "../texts.js";
import { normalized } from "../widget_filter.js";

const ALL = ["general", "country", "all"];
// The text typed into the search field of the full list.
const local = { text: "" };

// Changes the country after the question, if one is needed. From the full list the page leads
// back, as long as the user is still there.
function choose(app, code, { leave = false } = {}) {
  // While the frame asks for its country, its present one is an answer too.
  if (code === chosenCountry(app) && app.state.context.country_ask !== true) return null;
  return app.run("country", async () => {
    if (!(await confirmChange(app, code))) return;
    app.edits.change({ country: code });
    if (leave) app.backFrom(ALL);
  });
}

const countryRows = (app, entries, options) => {
  const chosen = chosenCountry(app);
  return entries.map(entry => choiceRow({ key: entry.code, title: entry.name, checked: entry.code === chosen, onclick: () => choose(app, entry.code, options) }));
};

// The offered countries. A chosen one that is not offered stands first, with its check mark.
function offeredView(app, list) {
  const chosen = chosenCountry(app);
  const offered = list.offered.some(entry => entry.code === chosen);
  const entries = offered ? list.offered : [{ code: chosen, name: countryName(app, chosen) }].concat(list.offered);
  return [
    choiceGroup(T.country, countryRows(app, entries, {})),
    group({ key: "other" }, row({ title: T.countryOther, href: app.href(...ALL), chevron: true })),
    note(T.countryHint),
  ];
}

// The countries did not come: why, and a way to ask again.
function failed(app) {
  return [
    status({ text: countriesProblem(), failed: true }),
    h("div", { key: "retry", class: "status-action" }, textButton(T.countryRetry, { onclick: () => loadCountries(app, { fresh: true }) })),
  ];
}

// A country is found by a part of its name (accents count for nothing) or by its code.
function found(list) {
  const wanted = normalized(local.text.trim());
  if (!wanted) return list.all;
  return list.all.filter(entry => normalized(entry.name).includes(wanted) || entry.code.toLowerCase() === wanted);
}

function allView(app, list) {
  const shown = found(list);
  const typed = event => {
    local.text = event.target.value;
    app.render();
  };
  return [
    filterField({ value: local.text, label: T.countrySearchLabel, placeholder: T.countrySearchPlaceholder, oninput: typed }),
    shown.length ? choiceGroup(T.countryOther, countryRows(app, shown, { leave: true })) : status({ title: T.countryNothingFound }),
  ];
}

function view(app, { all }) {
  const list = countriesNow(app);
  if (list === null && countriesProblem()) return failed(app);
  // The language of the frame changed while the page is open: the names come anew.
  if (list === null) loadCountries(app);
  if (list === null) return [status({ text: T.aboutLoading, waiting: true })];
  return all ? allView(app, list) : offeredView(app, list);
}

// The list is asked for anew when the page of the offered countries is entered (plugins may
// have come or gone). The full list starts with an empty search field, but not on the way back.
function enter(app, { all }, { back }) {
  if (all && !back) local.text = "";
  if (!all || countriesNow(app) === null) loadCountries(app, { fresh: !all });
}

// The offered countries and the full list are the same page with another `all`.
const page = {
  title: (app, { all }) => (all ? T.countryOther : T.country),
  enter,
  view,
  child: (app, name, { all }) => (!all && name === "all" ? { page, params: { all: true } } : null),
};

export default page;
