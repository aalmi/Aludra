// The question for the country of the frame at its first start (`context.country_ask` of the
// state): asked after the language, before anything else. It offers the
// countries with widgets of their own, the suggestion of the service first and preselected
// (from the time zone or the language), and "Anderes Land", which leads to the full list under
// Allgemein › Land und Region. The answer becomes the setting. The frame may ask on its own
// screen as well, and whichever is answered first decides (a question still open here then
// closes).
import { post } from "./api.js";
import { confirmChange, loadCountries } from "./country_list.js";
import { T } from "./texts.js";

const SETTINGS = "/api/v2/settings";
const OTHER = "other";
const PAGES = ["general", "country"];
// `open`: the question stands here or its countries are on their way, `shown`: its box is
// open. `leaving`: "Anderes Land" was chosen and the address of the full list is on its way.
// `failedAt`: the state shown when the countries or an answer did not get through, asked again
// with a newer one.
const local = { open: false, shown: false, leaving: false, failedAt: null };

const languageFirst = app => Boolean(app.state.language && app.state.language.ask);
// Whether the frame asks for its country now: after the language, and not while a country
// chosen on this page is on its way.
export const askingCountry = app =>
  Boolean(app.state && app.state.context.country_ask) && !languageFirst(app) && app.edits.coreValue("country", null) === null;

// On the pages of the countries the user chooses there: the question waits.
const onCountryPages = app => PAGES.every((name, index) => app.here()[index] === name);

// The suggestion first, also when it is no offered country, then the others offered.
function countryOptions(list) {
  const suggested = list.suggested && list.all.find(entry => entry.code === list.suggested);
  const offered = list.offered.filter(entry => entry.code !== list.suggested);
  const options = (suggested ? [suggested] : []).concat(offered).map(entry => ({ value: entry.code, label: entry.name }));
  return options.concat([{ value: OTHER, label: T.countryOther }]);
}

async function answer(app, code) {
  if (!(await confirmChange(app, code)) || !askingCountry(app)) return;
  const ticket = app.connection.ticket();
  try {
    await app.connection.adopt(await post(SETTINGS, { country: code }), ticket);
  } catch (error) {
    local.failedAt = app.state;
    throw error;
  }
}

async function ask(app) {
  local.open = true;
  const list = await loadCountries(app);
  // The countries did not come: asked again with the next state, without a notice (the frame
  // asks on its own screen too, and the user has nothing to do about it).
  if (list === null) {
    Object.assign(local, { open: false, failedAt: app.state });
    return null;
  }
  const box = { title: T.countryQuestion, text: T.countryQuestionText, options: countryOptions(list), preferred: list.suggested };
  local.shown = askingCountry(app);
  const chosen = local.shown ? await app.overlay.choose(box) : false;
  Object.assign(local, { open: false, shown: false });
  if (!chosen || !askingCountry(app)) return null;
  if (chosen !== OTHER) return answer(app, chosen);
  local.leaving = true;
  location.hash = app.href(...PAGES, "all");
  return null;
}

export function offerCountry(app) {
  if (local.shown && !askingCountry(app)) app.overlay.close(false);
  local.leaving = local.leaving && !onCountryPages(app);
  if (local.leaving) return;
  const again = local.failedAt === null || local.failedAt !== app.state;
  if (!askingCountry(app) || local.open || !again || app.overlay.isOpen() || onCountryPages(app)) return;
  local.failedAt = null;
  app.run("country-question", () => ask(app));
}
