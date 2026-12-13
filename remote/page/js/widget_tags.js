// The tag of a widget row: where the plugin runs or what it delivers,
// read from `coverage` of the state. Also the lists of names the page of a plugin shows.
import { T } from "./texts.js";

// "Deutsch", "Deutsch und Arabisch", "Deutsch, Arabisch und Englisch": whole sentences with
// placeholders, so that every language joins names its own way.
export function listText(names) {
  if (names.length === 0) return "";
  if (names.length === 1) return names[0];
  if (names.length === 2) return T.listPair({ first: names[0], last: names[1] });
  return T.listMore({ first: names[0], rest: listText(names.slice(1)) });
}

const namesOf = items => listText(items.map(item => item.name));

// A plugin of "Andere Länder" says where it runs instead: the countries, or only that it is meant
// for an area the place of the frame lies outside of.
function elsewhereTag(coverage) {
  if (coverage.misfit === "area" || coverage.countries.length === 0) return T.widgetTags.area;
  return T.widgetTags.only({ countries: namesOf(coverage.countries) });
}

// In this order: the languages of the content, the restriction of the plugin, its countries, an
// area, otherwise worldwide.
export function tagOf(entry) {
  const coverage = entry.coverage;
  if (!coverage) return "";
  if (entry.availability === "elsewhere") return elsewhereTag(coverage);
  if (coverage.languages.length > 0) return T.widgetTags.languages({ languages: namesOf(coverage.languages) });
  if (coverage.note) return coverage.note;
  if (coverage.countries.length > 0) return T.widgetTags.only({ countries: namesOf(coverage.countries) });
  return coverage.scope === "area" ? T.widgetTags.area : T.widgetTags.worldwide;
}

// The countries a plugin runs in, for the page of the plugin.
export function countriesText(coverage) {
  if (coverage.countries.length > 0) return namesOf(coverage.countries);
  return coverage.scope === "area" ? T.widgetTags.area : T.widgetWhere.everywhere;
}
