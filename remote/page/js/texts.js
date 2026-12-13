// The texts of the page in the language of the frame: one file per language, texts/<code>.json
// (remote/README.md, "Languages"). German is the source and complete. Whatever another language
// lacks is said in German. `T` keeps its identity while the language changes: a text without a
// value is a string, a sentence with values ("{name}") and a counted one ({"one", "other", ...})
// become functions that take the values as an object.
import { count, setLocale } from "./formats.js";

export const SOURCE = "de";
export const T = {};

const CATEGORIES = ["zero", "one", "two", "few", "many", "other"];
const PLACEHOLDER = /\{([A-Za-z_]+)\}/g;
const STORED = "aludra-language";
// Isolates (U+2068, U+2069): a value of the other direction neither turns the sentence nor is
// torn apart by it.
const FIRST_STRONG_ISOLATE = "⁨";
const POP_ISOLATE = "⁩";
const RIGHT_TO_LEFT = /[֐-ࣿיִ-﷿ﹰ-ﻼ]/;
const LEFT_TO_RIGHT = /[A-Za-z0-9À-ɏ]/;

// The plural rules of the families in service/frame_service/languages.json (Unicode CLDR).
const PLURALS = {
  one_other: n => (n === 1 ? "one" : "other"),
  one_below_two: n => (n === 0 || n === 1 ? "one" : "other"),
  arabic: n => {
    if (n !== Math.floor(n)) return "other";
    const rest = n % 100;
    if (n === 0 || n === 1 || n === 2) return ["zero", "one", "two"][n];
    if (rest >= 3 && rest <= 10) return "few";
    return rest >= 11 && rest <= 99 ? "many" : "other";
  },
};

// What is in use: the language asked for, the one whose texts are shown (German while the other
// has no file), its meta and the country of the frame.
const now = { wanted: "", language: "", meta: {}, country: "" };

const isPlural = value =>
  Boolean(value) && typeof value === "object" && !Array.isArray(value) && "other" in value && Object.keys(value).every(key => CATEGORIES.indexOf(key) >= 0);

const placeholders = text => (String(text).match(PLACEHOLDER) || []).map(found => found.slice(1, -1));

// A value put into a sentence: a number in the digits of the language, a text of the other
// direction in isolates.
function inserted(value) {
  if (typeof value === "number") return count(value);
  const text = value === undefined || value === null ? "" : String(value);
  const other = now.meta.direction === "rtl" ? LEFT_TO_RIGHT : RIGHT_TO_LEFT;
  return text && other.test(text) ? FIRST_STRONG_ISOLATE + text + POP_ISOLATE : text;
}

const fill = (text, values) => String(text).replace(PLACEHOLDER, (whole, name) => (values && name in values ? inserted(values[name]) : whole));

function sentence(text, names) {
  const said = values => fill(text, values);
  said.placeholders = names;
  return said;
}

function counted(forms, source) {
  const choose = PLURALS[now.meta.plural] || PLURALS.one_other;
  const said = values => fill(forms[choose(Math.abs(values.count))] || forms.other || source.other, values);
  said.placeholders = placeholders(Object.keys(source).map(key => source[key]).join(" "));
  return said;
}

// One text of the source in the shape the source gives it, said in the other language if it has it.
function built(source, other) {
  if (typeof source === "string") {
    const text = typeof other === "string" ? other : source;
    const names = placeholders(source);
    return names.length ? sentence(text, names) : text;
  }
  if (isPlural(source)) return counted(isPlural(other) ? other : source, source);
  if (Array.isArray(source)) return Array.isArray(other) && other.length === source.length ? other : source;
  const result = {};
  for (const key of Object.keys(source)) result[key] = built(source[key], other && typeof other === "object" ? other[key] : undefined);
  return result;
}

// The files asked for: code -> promise of the parsed file, of null when there is none.
const files = {};
// Counts the languages asked for: only the last one asked for is shown.
let asked = 0;

function fileOf(code) {
  if (!files[code]) {
    const address = new URL(`texts/${code}.json`, import.meta.url).href;
    files[code] = fetch(address).then(answer => {
      if (answer.status === 404) return null;
      if (!answer.ok) throw new Error(`texts of ${code}: ${answer.status}`);
      return answer.json();
    });
    files[code].catch(() => delete files[code]);
  }
  return files[code];
}

// The sentences needed before any script runs, kept for the next start (js/guard.js).
function remember() {
  const kept = { code: now.wanted, language: now.language, direction: now.meta.direction, before: T.beforeScripts };
  try {
    localStorage.setItem(STORED, JSON.stringify(kept));
  } catch (error) {
    return error;
  }
  return null;
}

// The language this browser showed last, "" if none is known.
export function rememberedLanguage() {
  try {
    const kept = JSON.parse(localStorage.getItem(STORED) || "{}");
    return typeof kept.code === "string" ? kept.code : "";
  } catch {
    return "";
  }
}

function apply(code, source, own) {
  const texts = own || source;
  now.wanted = code;
  now.language = own ? code : SOURCE;
  now.meta = { ...source.meta, ...(own ? own.meta : {}) };
  setLocale(now.language, now.country, now.meta.numbering, now.meta.clock);
  for (const key of Object.keys(T)) delete T[key];
  Object.assign(T, built(source, texts === source ? undefined : texts));
  delete T.meta;
  const root = document.documentElement;
  root.lang = now.language;
  root.dir = now.meta.direction === "rtl" ? "rtl" : "ltr";
  remember();
}

// Shows the texts of `code` (a missing file or a code that is none: German). Resolves once they
// are in `T`. Rejects when the texts could not be loaded (the frame did not answer), and `T`
// stays as it was.
export async function useLanguage(code) {
  const wanted = /^[a-z]{2,3}$/.test(code || "") ? code : SOURCE;
  asked += 1;
  const mine = asked;
  const source = await fileOf(SOURCE);
  if (!source) throw new Error("the texts of the source language are missing");
  const own = wanted === SOURCE ? null : await fileOf(wanted);
  if (mine === asked) apply(wanted, source, own);
}

// The language asked for last and the one shown ("de" while that one has no file of its own).
export const languageWanted = () => now.wanted;
export const languageShown = () => now.language;

// The country decides how numbers and dates are written. A change needs no new texts.
export function useCountry(country) {
  if (country === now.country) return;
  now.country = country || "";
  setLocale(now.language || SOURCE, now.country, now.meta.numbering, now.meta.clock);
}

// A text of a plugin description ({language: text}) in the language of the frame, else in English,
// else in German, else the first one given.
export function localized(texts, language) {
  if (!texts) return "";
  return texts[language] || texts.en || texts[SOURCE] || Object.values(texts)[0] || "";
}
