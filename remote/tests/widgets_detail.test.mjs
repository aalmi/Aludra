// variants: phone desktop
// The top of the page of a plugin and "Wo es läuft": large tile, name,
// category, the main button or the resting surface, then countries, frame, content and sources,
// all from the state. On the plugins of the device and the test plugins `abroad` (France) and
// `faraway` (an area around New Zealand), which do not run in Berlin.
import { check, finish } from "../../tests/lib/checks.mjs";
import { openPage, plugin, post, VARIANT } from "./lib/page.mjs";

const page = await openPage(VARIANT, { path: "widgets/p:news" });
const top = () => page.js("[document.querySelector('.widget-head-name').textContent, document.querySelector('.widget-head-category').textContent, (document.querySelector('.page .primary, .page .resting') || {}).textContent].join('|')");
const where = () => page.js("[...document.querySelectorAll('.widget-where .row')].map(r => r.querySelector('.row-name').textContent + '=' + r.querySelector('.row-value').textContent).join('|').replace(/[\u2066-\u2069]/g, '')");
const back = () => page.pressSelector(".bar-button");

// ----- a plugin that runs here and is on -----
// (Names of the other direction stand in isolates, U+2066 to U+2069, which `where` leaves out.)
await check("the top: name, category, Entfernen", top, "Nachrichten|Nachrichten und Geld|Entfernen");
await check("the tile is the large one, in the colour of the state", () => page.js("(t => [t.getBoundingClientRect().width > 50, t.style.getPropertyValue('--tile-color')].join())(document.querySelector('.widget-head .tile'))"), "true,#ff375f");
await check("below it the sentence about the widget", () => page.text(".widget-summary"), "Schlagzeilen im Wechsel, mit Foto, wo die Quelle es erlaubt.");
await check("Wo es läuft: countries, frame, languages of the content, sources", where, text => text.startsWith("Länder=Alle|Dein Rahmen=Deutschland, passt|Inhalt=Deutsch, Englisch, Spanisch, Italienisch, Französisch und Arabisch|Quellen=tagesschau.de, heise online, BBC News عربي,") && text.endsWith("und Deutsche Welle"));
await check("... under its heading", () => page.texts(".page .heading"), headings => headings[0] === "Wo es läuft");
await check("the settings follow", () => page.count(".page [role=radio]"), count => count > 0);
await page.press("Entfernen");
await check("Entfernen switches off, in the frame", async () => (await plugin("news")).enabled, false);
await check("... the main button says Hinzufügen and the settings are gone", async () => [await top(), await page.count(".page [role=radio]")].join("|"), "Nachrichten|Nachrichten und Geld|Hinzufügen|0");
await page.press("Hinzufügen");
await check("Hinzufügen switches on again", async () => (await plugin("news")).enabled, true);

// ----- restrictions and countries -----
await page.go("widgets/p:stocks");
await check("a restriction of the plugin stands as its content, two sources as Quellen", where, text => text.includes("Inhalt=Nur US-Börsen") && text.includes("Quellen=Finnhub und "));
await page.go("widgets/p:fuel");
await check("a plugin for this country names it", where, "Länder=Deutschland|Dein Rahmen=Deutschland, passt|Quelle=Tankerkönig (MTS-K)");

// ----- plugins that do not run here -----
await page.go("widgets/p:abroad");
await check("another country: the resting surface in place of the main button", top, "Anderswo|Sonstiges|In deinem Land nicht verfügbar (Deutschland)");
await check("... it is no button", () => page.js("document.querySelector('.page .resting').localName"), "p");
await check("... the frame in the warning colour, which says so in words too", () => page.js("(r => [r.querySelector('.row-value').textContent, getComputedStyle(r.querySelector('.row-value')).color].join('|'))(document.querySelector('.widget-where .row.is-misfit'))"), "Deutschland, nicht unterstützt|rgb(255, 69, 58)");
await check("... no settings and nothing to remove", () => page.js("[document.querySelectorAll('.page [role=switch]').length, document.querySelectorAll('.page .row.is-destructive').length].join()"), "0,0");
await page.go("widgets/p:faraway");
await check("an area the place lies outside of: its own sentence", top, "Weit weg|Sonstiges|Dein Ort liegt außerhalb des Gebiets");
await check("... and the frame says why", where, "Länder=Nur in einem bestimmten Gebiet|Dein Rahmen=Deutschland, Ort außerhalb des Gebiets");

// ----- a plugin that is on although it runs elsewhere (on before the service paused such) -----
// The service refuses to switch it on, so the state is imitated.
const ON_ABROAD = `(path, json) => {
  const entry = json && Array.isArray(json.plugins) && json.plugins.find(found => found.id === "abroad");
  if (!entry || window.abroadOff) return undefined;
  entry.enabled = true;
  entry.status = "empty";
  return json;
}`;
await page.fake({ after: ON_ABROAD });
await page.load("widgets");
await page.pressSelector(".page .fold");
await check("in the list it says Aktiv, in Andere Länder", () => page.js("(r => r.querySelector('.pill').textContent)([...document.querySelectorAll('.widget-row.is-elsewhere')].find(r => r.textContent.includes('Anderswo')))"), "Aktiv");
await page.pressSelector(".page .fold");
await page.press("Aktiv", { within: ".chip" });
await check("folded by the user, the chip Aktiv still opens the group for this hit", () => page.js("[document.querySelector('.page .fold').getAttribute('aria-expanded'), [...document.querySelectorAll('.widget-row.is-elsewhere')].map(r => r.querySelector('.row-name').firstChild.textContent).join()].join('|')"), "true|Anderswo");
await page.press("Anderswo: Aktiv");
await check("its page: the resting surface, and Entfernen below", () => page.js("[document.querySelector('.page .resting').textContent, [...document.querySelectorAll('.page .row.is-destructive')].map(r => r.textContent).join()].join('|')"), "In deinem Land nicht verfügbar (Deutschland)|Entfernen");
await page.js("(window.abroadOff = true, 1)");
await page.press("Entfernen");
await check("Entfernen sends it off", () => page.requestsTo("/api/v2/plugins/abroad", "POST").map(request => request.body).join(), '{"enabled":false}');
await page.fake(null);
await back();

// ----- a broken plugin -----
await page.load("widgets/p:broken");
await check("a description that is not valid: Hinzufügen is locked, the reason stands below", () => page.js("(b => [b.textContent, b.disabled, document.querySelector('.page .note.is-failed').textContent].join('|'))(document.querySelector('.page .primary'))"), "Hinzufügen|true|Die Beschreibung dieses Widgets ist ungültig. Es lässt sich nicht einschalten.");

// ----- a plugin that lacks a setting and whose description cannot be had -----
const NO_DESCRIPTION = `(path) => {
  if (!path.endsWith("/plugins/waste/describe")) return undefined;
  window.asked = (window.asked || 0) + 1;
  return {status: 503, body: {}};
}`;
await post("/api/v2/plugins/waste", { settings: { street: null } });
await page.fake({ before: NO_DESCRIPTION });
await page.load("widgets/p:waste");
await check("no description: what is missing and that the settings could not be loaded", () => page.texts(".page .note.is-failed"), texts => texts.length === 2 && texts[1] === "Die Einstellungen dieses Widgets ließen sich nicht laden.", { timeout: 15000 });
const before = await page.js("window.asked");
await page.press("Jetzt einrichten");
await check("... Jetzt einrichten asks again and leads to that sentence, read out as an alert", () => page.js("[document.activeElement.id, document.activeElement.getAttribute('role')].join()"), "widget-not-described,alert");
await check("... it was asked for once more", () => page.js("window.asked"), count => count > before);
await page.fake(null);

await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
