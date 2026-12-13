// variants: phone desktop
// "Land und Region" below "Allgemein": the countries with widgets of their own
// (`GET /api/v2/countries`, here Germany for the waste collection and France for the test plugin
// `abroad`), "Anderes Land" with every country and a search field, the question before a change
// that switches widgets off, and the sentences on "Widgets" about the plugins the service switched
// off for country or place (`context.country_paused`). Names and lists come from the service.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { api, openPage, post, state, VARIANT } from "./lib/page.mjs";

// The frame cannot name its countries (busy): the page says why.
// The preview of a change fails: the country is unknown to the service, or the frame is out of
// reach (as set in window.effectFails).
const EFFECT_FAILS = `(path) => {
  if (!path.endsWith("/effect") || !window.effectFails) return undefined;
  if (window.effectFails === "network") throw new TypeError("Failed to fetch");
  return {status: 404, body: {error: {code: "not_found", message: "no such country"}}};
}`;
const REFUSED = `(path) => {
  if (!path.endsWith("/api/v2/countries")) return undefined;
  window.countriesAsked = (window.countriesAsked || 0) + 1;
  return {status: 503, body: {error: {code: "busy", message: "busy"}}};
}`;

const page = await openPage(VARIANT, { path: "general" });
const service = await state();
const names = Object.fromEntries(service.plugins.map(entry => [entry.id, entry.name]));
const countryPosts = () => page.requestsTo("/api/v2/settings", "POST").filter(request => request.body.includes('"country"')).length;
const notes = () => page.texts(".page .note");
// The countries with widgets of their own, as the service names them in the language of the
// frame: they depend on the plugins that come with the device, so the test does not name them.
const offered = async () => (await api("/api/v2/countries")).offered.map(entry => entry.name);
// The rows of the page of the countries: those, with `first` before them, then "Anderes Land".
const countryRows = async (other, first = []) => [...first, ...(await offered()), other].join("|");
const paused = async () => (await state()).context.country_paused.map(entry => `${entry.id}:${entry.reason}`).join();

// ----- the row under "Allgemein" and the page of the countries -----
await check('"Allgemein" names the country of the frame', async () => (await page.row("Land und Region")).value, "Deutschland");
await page.press("Land und Region", { within: ".row" });
await check("the page of the countries", () => page.title(), "Land und Region");
await check("... the countries with widgets of their own, then another country", async () => (await page.rows()).join("|"), await countryRows("Anderes Land"));
await ok("... among them France, for the test plugin made for it", (await offered()).includes("Frankreich"));
await check("... with the check mark at the country of the frame", async () => (await page.row("Deutschland")).checked, "true");
await check("... the sentence says what the country decides", notes, list => list.some(text => text.includes("Zahlen und Daten") && text.includes("WLAN")));

// ----- a change that switches widgets off asks first -----
await page.press("Frankreich", { within: ".row" });
await check("France: the page asks first", () => page.text(".dialog-title"), "Land wechseln?");
await check("... naming the widget that does not run there, and what else the country decides", () => page.text(".dialog-text"), `Im neuen Land läuft ${names.waste} nicht und wird ausgeschaltet. Das Land bestimmt auch das WLAN und wie Zahlen und Daten geschrieben werden.`);
await page.press("Abbrechen", { within: ".dialog button" });
await check('"Abbrechen" changes nothing', async () => [(await state()).context.country, countryPosts(), (await page.row("Deutschland")).checked].join(), "DE,0,true");
await page.press("Frankreich", { within: ".row" });
await page.press("Wechseln", { within: ".dialog button" });
await check('"Wechseln": the frame is in France', async () => (await state()).context.country, "FR", { timeout: 3000 });
await check("... the service switched the waste collection off", paused, "waste:country");
await check("... the check mark moves", async () => (await page.row("Frankreich")).checked, "true");

// ----- the question names what comes back as well (the preview of the service) -----
await post("/api/v2/plugins/abroad", { enabled: true });
await page.press("Deutschland", { within: ".row" });
await check("back to Germany: the question names what goes and what comes back", () => page.text(".dialog-text"), `Im neuen Land läuft ${names.abroad} nicht und wird ausgeschaltet. ${names.waste} kommt dafür wieder. Das Land bestimmt auch das WLAN und wie Zahlen und Daten geschrieben werden.`);
await page.press("Abbrechen", { within: ".dialog button" });
await post("/api/v2/plugins/abroad", { enabled: false });
await check("... cancelled, the frame stays in France", async () => (await state()).context.country, "FR");

// ----- the sentence on "Widgets" -----
await page.go("widgets");
await check('"Widgets" says what was switched off and that it comes back', notes, list => list.includes(`In deinem Land (Frankreich) nicht verfügbar und ausgeschaltet: ${names.waste}. Das Widget kommt wieder, wenn du das Land zurückstellst.`));
await page.type("Name, Thema oder Land", "Wetter");
await check("... not while searching", notes, list => !list.some(text => text.startsWith("In deinem Land")));
await page.type("Name, Thema oder Land", "");

// ----- every country, with a search field -----
await page.go("general/country");
await page.press("Anderes Land", { within: ".row" });
await check('"Anderes Land": every country', () => page.rows(), rows => rows.length > 200 && rows.includes("Österreich") && rows.includes("Japan"));
await check("... named after the page that leads there", () => page.title(), "Anderes Land");
await page.type("Land suchen", "osterr");
await check("the search ignores accents and case", () => page.rows(), rows => rows.join("|") === "Österreich");
await page.type("Land suchen", "jp");
await check("... and finds a country by its code", () => page.rows(), rows => rows.join("|") === "Japan");
await page.type("Land suchen", "schwe");
await page.js("(document.querySelector('.page [role=radio]').focus(), 1)");
await page.key("ArrowDown");
await check("the arrow keys move among the countries found", async () => (await page.focused()).text, "Schweiz");
await page.key("ArrowDown");
await check("... round at the end", async () => (await page.focused()).text, "Schweden");
await page.type("Land suchen", "xyz");
await check("nothing found: it says so", () => page.text(".page .status-title"), "Kein Land gefunden");
await page.type("Land suchen", "Österreich");
await page.press("Österreich", { within: ".row" });
await check("a country without widgets that are on and do not run there: no question, the frame is in Austria", async () => (await state()).context.country, "AT", { timeout: 3000 });
await check("... and the page leads back", () => page.path(), "general/country");
await ok("... without a question", (await page.count(".dialog")) === 0);
await check("... it stands first among the countries, with the check mark", async () => (await page.rows()).join("|"), await countryRows("Anderes Land", ["Österreich"]));
await check('... the offered ones have none, "Anderes Land" names nothing', async () => [(await page.row("Österreich")).checked, (await page.row("Deutschland")).checked, (await page.row("Frankreich")).checked, (await page.row("Anderes Land")).value].join(), "true,false,false,");

// ----- back home: what was switched off comes back -----
await page.press("Deutschland", { within: ".row" });
await check("Germany again: the waste collection comes back", async () => [(await state()).context.country, await paused(), (await state()).plugins.find(entry => entry.id === "waste").enabled].join(), "DE,,true", { timeout: 3000 });
await page.go("widgets");
await check("... and the sentence goes", notes, list => !list.some(text => text.startsWith("In deinem Land")));

// ----- several widgets: one sentence that names them all -----
await post("/api/v2/plugins/fuel", { enabled: true });
await page.go("general/country");
await page.press("Frankreich", { within: ".row" });
await check("two widgets: the question names both", () => page.text(".dialog-text"), text => text.startsWith(`Im neuen Land laufen ${names.waste} und ${names.fuel} nicht und werden ausgeschaltet.`) || text.startsWith(`Im neuen Land laufen ${names.fuel} und ${names.waste} nicht und werden ausgeschaltet.`));
await page.press("Wechseln", { within: ".dialog button" });
await check("... both are switched off", async () => (await paused()).split(",").sort().join(), "fuel:country,waste:country", { timeout: 3000 });
await page.go("widgets");
await check("... and the sentence names both", notes, list => list.some(text => text.startsWith("In deinem Land (Frankreich) nicht verfügbar und ausgeschaltet: ") && text.endsWith(". Sie kommen wieder, wenn du das Land zurückstellst.")));
await post("/api/v2/settings", { country: "DE" });
await post("/api/v2/plugins/fuel", { enabled: false });

// ----- a place outside the area of a plugin -----
await post("/api/v2/settings", { place: { name: "Wellington", lat: -41.29, lon: 174.78 } });
await post("/api/v2/plugins/faraway", { enabled: true });
await post("/api/v2/settings", { place: { name: "Berlin", lat: 52.52, lon: 13.405 } });
await check("a place outside the area: its own sentence", notes, list => list.includes(`Dein Ort liegt außerhalb des Gebiets von ${names.faraway}. Das Widget ist ausgeschaltet und kommt wieder, wenn du den Ort zurückstellst.`), { timeout: 8000 });
await post("/api/v2/settings", { place: { name: "Wellington", lat: -41.29, lon: 174.78 } });
await check("... the place back: the plugin is on again, the sentence is gone", async () => [(await state()).plugins.find(entry => entry.id === "faraway").enabled, (await notes()).some(text => text.startsWith("Dein Ort"))].join(), "true,false", { timeout: 8000 });
await post("/api/v2/plugins/faraway", { enabled: false });
await post("/api/v2/settings", { place: { name: "Berlin", lat: 52.52, lon: 13.405 } });

// ----- the names follow the language of the frame -----
await page.go("general/country");
await post("/api/v2/settings", { language: "en" });
await check("in English: the countries in English", async () => (await page.rows()).join("|") === (await countryRows("Other country")) && (await page.rows()).includes("France"), true, { timeout: 8000 });
await post("/api/v2/settings", { language: "de" });
await check("... and in German again", async () => (await page.rows()).join("|") === (await countryRows("Anderes Land")) && (await page.rows()).includes("Frankreich"), true, { timeout: 8000 });

// ----- Arabic: right to left, the names in Arabic, no suggestion from the language -----
await post("/api/v2/settings", { language: "ar" });
const arabic = await api("/api/v2/countries");
await check("in Arabic the page runs right to left", () => page.js("document.documentElement.dir"), "rtl", { timeout: 8000 });
await check("... with the names of the service in Arabic", () => page.rows(), rows => rows.join("|") === [...arabic.offered.map(entry => entry.name), "بلد آخر"].join("|"), { timeout: 8000 });
await check("... the check mark stays at Germany", async () => (await page.row(arabic.offered.find(entry => entry.code === "DE").name)).checked, "true");
await ok("... and Arabic suggests no country", arabic.suggested === null);
await post("/api/v2/settings", { language: "de" });
await check("... German again", () => page.js("document.documentElement.dir"), "ltr", { timeout: 8000 });

// ----- the preview fails: nothing changes, the notice says why -----
const failing = await openPage(VARIANT, { path: "general/country", fake: { before: EFFECT_FAILS } });
await failing.js("(window.effectFails = 'unknown', 1)");
await failing.press("Frankreich", { within: ".row" });
await check("a country the service does not know: the notice says so", () => failing.notice(), "Die Änderung wurde nicht gespeichert. Dieses Land kennt Aludra nicht.", { timeout: 3000 });
await failing.js("(window.effectFails = 'network', 1)");
await failing.press("Frankreich", { within: ".row" });
await check("the frame out of reach: the notice says so", () => failing.notice(), "Die Änderung wurde nicht gespeichert. Aludra ist gerade nicht erreichbar.", { timeout: 3000 });
await ok("... no question, the frame stays in Germany", (await failing.count(".dialog")) === 0 && (await state()).context.country === "DE");
await failing.close();

// ----- the countries do not come -----
const refused = await openPage(VARIANT, { path: "general/country", fake: { before: REFUSED } });
await check("the countries do not come: a sentence says so", () => refused.count(".page .status.is-failed"), 1);
await ok("... and no row stands there", (await refused.rows()).length === 0);
await refused.press("Erneut versuchen");
await check('"Erneut versuchen" asks again', () => refused.js("window.countriesAsked"), 2);
await check("... and says it again when the frame refuses again", () => refused.count(".page .status.is-failed"), 1);

await ok("no errors in the pages", (await page.pageErrors()).length + (await refused.pageErrors()).length === 0, [...(await page.pageErrors()), ...(await refused.pageErrors())].join(" | "));
await finish(page, refused);
