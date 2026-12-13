// "Sprache", below "Allgemein": the languages of the frame, each by its own name and in its own
// direction, with a check mark at the one in use. One language for the whole frame: the tablet,
// its plugins and this page follow the choice (docs/translations.md).
import { choiceGroup, choiceRow, note } from "../parts.js";
import { h } from "../render.js";
import { T } from "../texts.js";

// The name of a language as it calls itself, marked so that it is read and laid out as such.
export const ownName = entry => h("span", { lang: entry.code, dir: entry.direction === "rtl" ? "rtl" : "ltr" }, entry.name);

// The entry of the language in use (or chosen a moment ago), null if the frame names none.
export function languageNow(app) {
  const code = app.edits.coreValue("language", app.state.context.language);
  return app.state.language.available.find(entry => entry.code === code) || null;
}

function view(app) {
  const chosen = languageNow(app);
  const rows = app.state.language.available.map(entry =>
    choiceRow({ key: entry.code, title: ownName(entry), checked: chosen !== null && entry.code === chosen.code, onclick: () => app.edits.change({ language: entry.code }) }),
  );
  return [choiceGroup(T.language, rows), note(T.languageHint)];
}

export default {
  title: () => T.language,
  view,
};
