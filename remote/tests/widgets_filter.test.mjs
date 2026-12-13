// browsers: chrome safari
// variants: phone desktop
// The chips of "Widgets": "Alle", "Aktiv", "Aus", "Einrichten", one
// chosen, nothing stored. Under "Alle" and "Aus" the group "Andere Länder" stays, under "Aktiv" and
// "Einrichten" it goes. While a chip narrows the list, "Anordnung" is not to be seen. Which chip a
// plugin falls under follows its pill. Where the chips do not fit in one line they wrap.
import { check, finish } from "../../tests/lib/checks.mjs";
import { BROWSER, openPage, post, state, VARIANT } from "./lib/browser.mjs";

const page = await openPage(VARIANT, { path: "widgets" });
const service = await state();
const listed = () => page.js("[...document.querySelectorAll('.page .widget-row .row-name')].map(e => e.firstChild.textContent).join('|')");
const pills = () => page.js("[...new Set([...document.querySelectorAll('.page .widget-row .pill')].map(e => e.textContent))].sort().join()");
const chips = () => page.js("[...document.querySelectorAll('.page .chip')].map(b => b.textContent + ':' + b.getAttribute('aria-pressed')).join()");
const shown = selector => page.js(`Boolean(document.querySelector(${JSON.stringify(selector)}))`);
const arrangement = () => page.js("[...document.querySelectorAll('.page h2')].some(h => h.textContent === 'Anordnung')");
const names = async list => (await state()).plugins.filter(list).map(entry => entry.name);
const waitForSetup = () => page.until("[...document.querySelectorAll('.page .pill')].some(e => e.textContent === 'Einrichten')", { timeout: 15000 });

// Nothing left under a chip.
await page.press("Einrichten", { within: ".chip" });
await check("nothing to set up: Nichts gefunden with Filter zurücksetzen", () => page.js("[document.querySelector('.page .status').textContent, document.querySelector('.page .status-action button').textContent].join('|')"), "Nichts gefunden|Filter zurücksetzen");
await page.press("Filter zurücksetzen");
await check("... which chooses Alle again, with the arrangement", async () => [await chips(), await arrangement()].join("|"), "Alle:true,Aktiv:false,Aus:false,Einrichten:false|true");

await post("/api/v2/plugins/waste", { settings: { street: null } });
await waitForSetup();
await check("four chips in a group with a name, Alle chosen", () => page.js("(g => [g.getAttribute('role'), g.getAttribute('aria-label'), g.querySelectorAll('button').length].join())(document.querySelector('.page .chips'))"), "group,Widgets filtern,4");
await check("... each says whether it is chosen", chips, "Alle:true,Aktiv:false,Aus:false,Einrichten:false");
await check("Alle: every pill there is, Andere Länder and Anordnung", async () => [await pills(), await shown(".page .fold"), await arrangement()].join("|"), "Aktiv,Einrichten,Gestört,Hinzufügen|true|true");

await page.press("Aktiv", { within: ".chip" });
await check("Aktiv: chosen alone", chips, "Alle:false,Aktiv:true,Aus:false,Einrichten:false");
const active = (await names(entry => entry.enabled && entry.status !== "setup")).sort().join("|");
await check("... only the plugins that are on and lack nothing", listed, text => text.split("|").sort().join("|") === active);
await check("... without Andere Länder and without Anordnung", async () => [await shown(".page .fold"), await arrangement()].join(), "false,false");
await check("... the number of hits is announced politely", () => page.js("(e => [e.getAttribute('aria-live'), e.textContent].join('|'))(document.querySelector('.page [aria-live]'))"), text => /^polite\|\d+ Treffer$/.test(text));

await page.press("Aus", { within: ".chip" });
await check("Aus: the plugins that are off, Andere Länder folded below", async () => [await pills(), await page.js("document.querySelector('.page .fold').getAttribute('aria-expanded')"), await arrangement()].join("|"), "Gestört,Hinzufügen|false|false");
await page.pressSelector(".page .fold");
await check("... opened, it holds the plugins for elsewhere", () => page.js("document.querySelectorAll('.page .widget-row.is-elsewhere').length"), 2);

await page.press("Einrichten", { within: ".chip" });
await check("Einrichten: only the plugin that lacks a setting, no Andere Länder", async () => [await listed(), await shown(".page .fold")].join("|"), `${service.plugins.find(entry => entry.id === "waste").name}|false`);

// Switched on from its pill under "Aus", a plugin leaves the list: the focus must not get lost.
await page.press("Aus", { within: ".chip" });
const first = await page.js("document.querySelector('.page button.pill').getAttribute('aria-label')");
if (page.kind === "desktop") {
  await page.js("(document.querySelector('.page button.pill').focus(), 1)");
  await page.key(" ");
} else {
  await page.press(first);
}
await check("Aus: a plugin switched on from its pill leaves the list", () => page.js(`[...document.querySelectorAll('.page button.pill')].some(b => b.getAttribute('aria-label') === ${JSON.stringify(first)})`), false);
await check("... and the focus goes to the row that took its place", () => page.js("Boolean(document.activeElement.closest('.widget-row'))"), true);
await post(`/api/v2/plugins/${service.plugins.find(entry => `${entry.name} hinzufügen` === first).id}`, { enabled: false });


// Nothing is kept: the page of a plugin and back keeps the chip, the section opened anew does not.
await page.press("Aus", { within: ".chip" });
await page.pressSelector(".page .widget-row a.row");
await page.pressSelector(".bar-button");
await check("back from the page of a plugin the chip is still chosen", chips, "Alle:false,Aktiv:false,Aus:true,Einrichten:false");
await page.go("display");
await page.go("widgets");
await check("the section opened anew starts with Alle", chips, "Alle:true,Aktiv:false,Aus:false,Einrichten:false");

// The longest names of the chips (Spanish and French) on the width of a phone: they wrap, none
// is cut off at the edge.
const INSIDE = "(c => [...c.querySelectorAll('.chip')].every(b => b.getBoundingClientRect().right <= c.getBoundingClientRect().right + 0.5 && b.getBoundingClientRect().left >= c.getBoundingClientRect().left - 0.5))(document.querySelector('.page .chips'))";
for (const language of ["es", "fr", "ar"]) {
  await post("/api/v2/settings", { language });
  await page.until(`document.documentElement.lang === "${language}"`, { timeout: 10000 });
  await check(`${language}: every chip stands whole inside the row`, () => page.js(INSIDE), true);
}
await post("/api/v2/settings", { language: "de" });
await page.until('document.documentElement.lang === "de"', { timeout: 10000 });

// Safari leaves buttons out of the Tab order unless its setting or Option says otherwise.
if (page.kind === "desktop" && BROWSER === "chrome") {
  // With the keyboard: Tab reaches the chips after the field, Space chooses.
  await page.js("(document.querySelector('.page .search input').focus(), 1)");
  await page.key("Tab");
  await page.key("Tab");
  await page.key(" ");
  await check("keyboard: Tab from the field to the second chip, Space chooses it", chips, "Alle:false,Aktiv:true,Aus:false,Einrichten:false");
}

await check("no errors in the page", () => page.pageErrors(), errors => errors.length === 0);
await finish(page);
