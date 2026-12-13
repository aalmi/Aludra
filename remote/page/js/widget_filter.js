// What the search and the chips of "Widgets" leave of the plugins: the hits above, among the
// plugins that run here, and those in "Andere Länder". Where a plugin runs is read from the
// state (`availability`), never worked out here.
import { tagOf } from "./widget_tags.js";
import { T } from "./texts.js";

// Accents and Arabic vowel signs count for nothing: after the decomposition of NFD they are
// marks of their own (combining diacritics, harakat, the dagger alif and the stretching tatweel).
// Spelled as ranges, since property escapes are newer than the lower bound of Firefox.
const MARKS = /[\u0300-\u036f]|[\u0610-\u061a]|\u0640|[\u064b-\u065f]|\u0670/g;

export const CHIPS = ["all", "active", "off", "setup"];

// A text as the search compares it: without accents and vowel signs, in small letters.
export function normalized(text) {
  return String(text || "").normalize("NFD").replace(MARKS, "").toLowerCase();
}

// What the pill of a plugin says, and so what the chips sort it by: "elsewhere" (does not run
// here), "faulty", "add" (off), "setup" (on, a setting is missing) or "active". A plugin that is
// on although it runs elsewhere (switched on before the service paused such plugins) is "active":
// it stays findable and its page offers to remove it.
export function standing(app, entry) {
  const on = app.edits.pluginEnabled(entry);
  if (entry.availability === "elsewhere" && !on) return "elsewhere";
  if (entry.status === "error") return "faulty";
  if (!on) return "add";
  return entry.status === "setup" ? "setup" : "active";
}

const CHOSEN = {
  all: () => true,
  active: (app, entry) => app.edits.pluginEnabled(entry) && standing(app, entry) !== "setup",
  off: (app, entry) => !app.edits.pluginEnabled(entry),
  setup: (app, entry) => standing(app, entry) === "setup",
};

// The words a plugin is found by: name, summary, the name of its category and its tag.
function words(app, entry) {
  return normalized([entry.name, entry.summary, T.widgetCategories[entry.category] || T.widgetCategories.other, tagOf(entry)].join(" "));
}

// `text`: what was typed, `chip`: one of CHIPS. `here`: the hits among the plugins that run here,
// in the order of the frame. `abroad`: those of "Andere Länder". `filtering`: the user narrows
// the list (a text or a chip other than "all").
export function filtered(app, text, chip) {
  const wanted = normalized(text.trim());
  const chosen = CHOSEN[chip] || CHOSEN.all;
  const hits = app.state.plugins.filter(entry => chosen(app, entry) && (!wanted || words(app, entry).indexOf(wanted) >= 0));
  return {
    here: hits.filter(entry => entry.availability !== "elsewhere"),
    abroad: hits.filter(entry => entry.availability === "elsewhere"),
    filtering: wanted !== "" || chip !== "all",
    searching: wanted !== "",
  };
}
