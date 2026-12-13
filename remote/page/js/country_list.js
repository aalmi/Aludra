// The countries as the service names them (`GET /api/v2/countries`), for the page "Land und
// Region" and the question at the first start. The names are in the language of the frame: a
// list asked for in another language is not used. And the question before a change of country
// that switches widgets off, with what the service says the change would do.
import { get } from "./api.js";
import { T } from "./texts.js";
import { listText } from "./widget_tags.js";

const COUNTRIES = "/api/v2/countries";
const CODE = /^[A-Z]{2}$/;
// `list`: the last answer, in `language`. `problem`: why the last request failed.
// `request` counts the requests: only the answer to the last one counts.
const local = { language: "", list: null, problem: "", request: 0, asking: null };

const isCountry = entry => Boolean(entry) && CODE.test(entry.code) && typeof entry.name === "string";
const countries = value => (Array.isArray(value) ? value.filter(isCountry) : []);

// The answer as the pages use it: lists of {code, name}, a code or null.
function checked(answer) {
  const code = value => (typeof value === "string" && CODE.test(value) ? value : null);
  return { current: code(answer.current), suggested: code(answer.suggested), offered: countries(answer.offered), all: countries(answer.all) };
}

// The list in the language of the frame, null while there is none.
export const countriesNow = app => (local.language === app.state.context.language ? local.list : null);
export const countriesProblem = () => local.problem;

// Asks for the list. Resolves to it, or to null when the request failed (`countriesProblem`).
// Without `fresh` a list in the language of the frame, or one on its way, is taken as it is.
export function loadCountries(app, { fresh = false } = {}) {
  const language = app.state.context.language;
  const known = local.language === language && (local.asking || local.list);
  if (known && !fresh) return local.asking || Promise.resolve(local.list);
  if (local.language !== language) local.list = null;
  Object.assign(local, { language, problem: "", request: local.request + 1 });
  const mine = local.request;
  const done = list => {
    if (mine !== local.request) return countriesNow(app);
    local.asking = null;
    app.render();
    return list;
  };
  local.asking = get(COUNTRIES).then(
    answer => {
      if (mine === local.request) local.list = checked(answer);
      return done(local.list);
    },
    error => {
      // A refusal without a sentence of its own must still read as one, else the page waits.
      if (mine === local.request) local.problem = error.message || T.errorOther;
      return done(null);
    },
  );
  return local.asking;
}

// The country chosen: the one waiting to be sent, else the one of the frame.
export const chosenCountry = app => app.edits.coreValue("country", app.state.context.country);

// The name of a country in the language of the frame, the code itself when the list lacks it.
export function countryName(app, code) {
  if (code === app.state.context.country && typeof app.state.context.country_name === "string") return app.state.context.country_name;
  const list = countriesNow(app);
  const found = list && list.all.find(entry => entry.code === code);
  return found ? found.name : code;
}

const effectPath = code => `${COUNTRIES}/${encodeURIComponent(code)}/effect`;
const pluginNames = value => (Array.isArray(value) ? value.filter(entry => entry && typeof entry.name === "string").map(entry => entry.name) : []);

// What the service says a change to `code` would do (`GET /api/v2/countries/<code>/effect`):
// the names of the plugins it would switch off and of those it would bring back. A failure
// becomes the sentence that the change was not made, with the reason.
async function effectOf(code) {
  try {
    const answer = await get(effectPath(code));
    return { pause: pluginNames(answer.would_pause), back: pluginNames(answer.would_return) };
  } catch (error) {
    const reason = error.code === "not_found" ? T.countryUnknown : error.message || T.errorOther;
    throw new Error(T.notSaved({ reason }), { cause: error });
  }
}

// Asks before a change to `code` that switches widgets off, naming those that come back with it
// too. Resolves to true if the change may be made. Rejects when the service could not tell.
export async function confirmChange(app, code) {
  const effect = await effectOf(code);
  if (effect.pause.length === 0) return true;
  const sentences = [T.countryChangeText({ count: effect.pause.length, names: listText(effect.pause) })];
  if (effect.back.length) sentences.push(T.countryChangeReturn({ count: effect.back.length, names: listText(effect.back) }));
  sentences.push(T.countryChangeAlso);
  return app.overlay.ask({ title: T.countryChangeTitle, text: sentences.join(" "), confirm: T.countryChange, destructive: false });
}
