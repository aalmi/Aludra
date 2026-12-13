// language: ask
// country: ask
// The question for the country at the first start: after the language,
// before anything else, with the suggestion of the service first and preselected, the other
// countries with widgets of their own, and "Anderes Land", which leads to the full list. The
// suggestion is imitated: one without widgets of its own, and none. Answered on one page, the
// question closes on the others.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { api, openPage, sleep, state } from "./lib/page.mjs";

// The service suggests a country: one that has no widgets of its own on this page, none on the other.
const suggesting = code => `(path, json) => {
  if (path.endsWith("/api/v2/countries") && json) json.suggested = ${JSON.stringify(code)};
  return json;
}`;
const countries = await api("/api/v2/countries");
const unitedStates = countries.all.find(entry => entry.code === "US").name;
// The countries with widgets of their own depend on the plugins of the device: taken from the service.
const offered = countries.offered.map(entry => entry.name);
const page = await openPage("desktop", { fake: { after: suggesting("US") } });
const other = await openPage("phone", { fake: { after: suggesting(null) } });
const buttons = which => which.texts(".dialog-buttons button");

await check("the language is asked first", () => page.text(".dialog-title"), "Sprache wählen");
await page.press("Deutsch", { within: "button" });
await check("then the country", () => page.text(".dialog-title"), "Land wählen", { timeout: 5000 });
await check("... with what the country decides and where to change it", () => page.text(".dialog-text"), text => text.includes("WLAN") && text.includes("Allgemein › Land und Region"));
await check("... the suggestion first, also without widgets of its own, then the countries with widgets, then another country", () => buttons(page), list => list.join("|") === [unitedStates, ...offered.filter(name => name !== unitedStates), "Anderes Land"].join("|"));
await check("... the suggestion preselected: bold and with the focus", () => page.js("(b => [b.classList.contains('is-preferred'), document.activeElement === b].join())(document.querySelector('.dialog-buttons button'))"), "true,true");
await check("... the others are not", () => page.count(".dialog-buttons .is-preferred"), 1);
await page.key("Escape");
await check("... Escape does not put the question away", () => page.count(".dialog"), 1);

// ----- "Anderes Land": the full list, the question waits meanwhile -----
await page.press("Anderes Land", { within: "button" });
await check('"Anderes Land" leads to every country', () => page.path(), "general/country/all");
await check("... where the question does not stand in the way", () => page.count(".dialog"), 0);
await ok("... and the frame still asks", (await state()).context.country_ask === true);
await page.go("photos");
await check("leaving the countries unanswered: the question comes back", () => page.text(".dialog-title"), "Land wählen", { timeout: 5000 });

// ----- the answer -----
await check("the other page asks as well", () => other.text(".dialog-title"), "Land wählen", { timeout: 8000 });
await check("... without a suggestion: the countries with widgets, none of them preselected", async () => [(await buttons(other)).join("|"), await other.count(".dialog-buttons .is-preferred")].join(), `${[...offered, "Anderes Land"].join("|")},0`);
await page.viewport(390, 360, false);
await check("in a low window the box fits and its answers stay in view", () => page.js("(d => d.getBoundingClientRect().top >= 0 && d.getBoundingClientRect().bottom <= innerHeight && d.querySelector('.dialog-buttons').clientHeight >= 46)(document.querySelector('.dialog'))"), true);
await page.viewport(1280, 800, false);
await page.press("Deutschland", { within: "button" });
await check("the answer becomes the setting", async () => [(await state()).context.country, (await state()).context.country_ask].join(), "DE,false", { timeout: 3000 });
await check("... the question is gone", () => page.count(".dialog"), 0);
await check("... also on the other page", () => other.count(".dialog"), 0, { timeout: 8000 });
await sleep(500);
await ok("... and it does not come back", (await page.count(".dialog")) === 0);

await ok("no errors in the pages", (await page.pageErrors()).length + (await other.pageErrors()).length === 0, [...(await page.pageErrors()), ...(await other.pageErrors())].join(" | "));
await finish(page, other);
