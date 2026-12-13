// variants: phone desktop
// Section "Widgets" in the style of an app store: the groups come from
// the state alone (`availability`, `category`, `icon`, `summary`, `coverage`), no plugin is known
// by name. The test plugins `abroad` (made for France) and `faraway` (an area around New Zealand,
// across the date line) stand in "Andere Länder" as long as the frame is in Germany and in Berlin.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { openPage, plugin, post, state, VARIANT } from "./lib/page.mjs";

const page = await openPage(VARIANT, { path: "widgets" });
const service = await state();
const names = Object.fromEntries(service.plugins.map(entry => [entry.id, entry.name]));
const quoted = JSON.stringify;
// In the page: the widget row of a plugin by its name.
const ROW = name => `[...document.querySelectorAll(".page .widget-row")].find(r => r.querySelector(".row-name").firstChild.textContent === ${quoted(name)})`;
const pillOf = name => page.js(`(r => r ? r.querySelector(".pill").textContent : null)(${ROW(name)})`);
const tagOf = name => page.js(`(r => r ? r.querySelector(".widget-tag").textContent : null)(${ROW(name)})`);
const headings = () => page.texts(".page h2.heading");
// The names in the group under a heading.
const groupOf = heading => page.js(`(h => h ? [...h.nextElementSibling.querySelectorAll(".row-name")].map(e => e.firstChild.textContent) : null)([...document.querySelectorAll(".page h2.heading")].find(e => e.textContent === ${quoted(heading)}))`);
const inOrder = list => service.plugins.filter(list).map(entry => entry.name).join("|");
const fold = () => page.js("(b => b ? [b.getAttribute('aria-expanded'), b.textContent, document.getElementById(b.getAttribute('aria-controls')).hidden].join('|') : null)(document.querySelector('.page .fold'))");

// ----- the groups -----
await check("headings: for the country, the categories with worldwide plugins, other countries, arrangement", async () => (await headings()).join(), "Für dein Land: Deutschland,Zeit und Wetter,Nachrichten und Geld,Zuhause,Sonstiges,Andere Länder2,Anordnung");
await check("the headings of the groups are headings of the second level", () => page.count(".page h2.heading"), 7);
await check('"Für dein Land: Deutschland": the plugins the state calls local, in the order of the frame', () => groupOf("Für dein Land: Deutschland"), list => list.join("|") === inOrder(entry => entry.availability === "local"));
await check("a category: its worldwide plugins in the order of the frame", () => groupOf("Zeit und Wetter"), list => list.join("|") === inOrder(entry => entry.availability === "worldwide" && entry.category === "time_weather"));
await check('"Andere Länder" is folded, with its number', fold, "false|Andere Länder2|true");
await check("... its rows are not to be seen", () => page.count(".page .widget-row.is-elsewhere"), 0);

// ----- rows, tags, pills -----
await check("a row: name, the summary of the state as second line, the tag below", () => page.js(`(r => [r.querySelector(".row-subtitle").textContent, r.querySelector(".widget-tag").textContent].join("|"))(${ROW(names.weather)})`), `${service.plugins.find(e => e.id === "weather").summary}|Weltweit`);
await check("tag: the languages of the content come first", () => tagOf(names.news), "Inhalte auf Deutsch, Englisch, Spanisch, Italienisch, Französisch und Arabisch");
await check("tag: else the restriction of the plugin", () => tagOf(names.stocks), "Nur US-Börsen");
await check("tag: else its countries", () => tagOf(names.fuel), "Nur Deutschland");
await check("the tile takes drawing and colour from the state", () => page.js(`(t => [t.style.getPropertyValue("--tile-color"), t.querySelector("path").getAttribute("d").length > 20].join())(${ROW(names.weather)}.querySelector(".tile"))`), "#32ade6,true");
await check("a plugin without a drawing gets the neutral tile", () => page.js(`(t => t.style.getPropertyValue("--tile-color") + "|" + t.querySelector("path").getAttribute("d"))(${ROW(names.every)}.querySelector(".tile"))`), "|M8 8h.01M16 8h.01M8 16h.01M16 16h.01");
await check("pills: a switched-on plugin is Aktiv, a switched-off one Hinzufügen, a broken one Gestört", async () => [await pillOf(names.weather), await pillOf(names.every), await pillOf(names.broken)].join(), "Aktiv,Hinzufügen,Gestört");
await check("the pill is a button of its own beside the link of the row, and names what it does", () => page.js(`(r => [r.firstChild.localName, r.lastChild.localName, r.lastChild.getAttribute("aria-label")].join())(${ROW(names.every)})`), `a,button,${names.every} hinzufügen`);
await check("every pill and the fold can be hit: at least 44 high", () => page.js("[...document.querySelectorAll('.page button.pill, .page .fold, .page .chip')].every(b => b.getBoundingClientRect().height >= 44)"), true);

// ----- "Andere Länder" -----
await page.pressSelector(".page .fold");
await check("a tap opens it", fold, "true|Andere Länder2|false");
await check("its rows are quiet: pale tile, name in the quiet colour, Nicht hier as text", () => page.js(`(r => [getComputedStyle(r.querySelector(".tile")).opacity < 1, getComputedStyle(r.querySelector(".row-name bdi")).color !== getComputedStyle(${ROW(names.weather)}.querySelector(".row-name bdi")).color, r.querySelector(".pill").localName, r.querySelector(".pill").textContent].join())(${ROW(names.abroad)})`), "true,true,span,Nicht hier");
await check("their tags say where they run", async () => [await tagOf(names.abroad), await tagOf(names.faraway)].join("|"), "Nur Frankreich|Nur in einem bestimmten Gebiet");
await page.pressSelector(".page .fold");
await check("a second tap folds it", fold, "false|Andere Länder2|true");

// The area of a plugin against the place of the frame, worked out by the service. The page
// only follows `availability`.
const PLACES = [
  ["a place inside the area (Wellington)", { name: "Wellington", lat: -41.29, lon: 174.78 }, true],
  ["a place inside, east of the date line", { name: "Osten", lat: -44, lon: -176.5 }, true],
  ["a place beyond its eastern edge", { name: "Ostrand", lat: -44, lon: -174.9 }, false],
  ["a frame without a place", null, true],
  ["Berlin again", { name: "Berlin", lat: 52.52, lon: 13.405 }, false],
];
for (const [what, place, here] of PLACES) {
  await post("/api/v2/settings", { place });
  await check(`${what}: the plugin stands ${here ? 'under "Sonstiges"' : 'in "Andere Länder"'}`, async () => [((await groupOf("Sonstiges")) || []).includes(names.faraway), (await fold()).includes(here ? "Andere Länder1" : "Andere Länder2")].join(), `${here},true`);
}

// ----- the pills at work -----
await page.press(`${names.every} hinzufügen`);
await check("Hinzufügen switches on, in the frame", async () => (await plugin("every")).enabled, true);
await check("... and the pill says Aktiv", () => pillOf(names.every), "Aktiv");
await page.press(`${names.every}: Aktiv`);
await check("Aktiv opens the page of the plugin, it does not switch off", async () => [await page.path(), (await plugin("every")).enabled].join(), "widgets/p:every,true");
await page.pressSelector(".bar-button");
await post("/api/v2/plugins/every", { enabled: false });

// A plugin that lacks a setting.
await post("/api/v2/plugins/waste", { settings: { street: null } });
await check("a plugin that lacks a setting says Einrichten (seen without a reload)", () => pillOf(names.waste), "Einrichten", { timeout: 15000 });
await page.press(`${names.waste}: Einrichten`);
await check("its page: Jetzt einrichten as main button, what is missing in the warning colour", () => page.js("(n => [document.querySelector('.page .primary').textContent, n.textContent.length > 12, n.classList.contains('is-failed')].join('|'))(document.querySelector('.page .note.is-failed'))"), "Jetzt einrichten|true|true");
await page.press("Jetzt einrichten");
await check("... which takes the focus to the first setting", () => page.js("(e => Boolean(e.closest('.row')) && Boolean(document.getElementById('widget-settings').compareDocumentPosition(e) & Node.DOCUMENT_POSITION_FOLLOWING))(document.activeElement)"), true);
await check("... and below the settings it can be removed", () => page.js("(r => r && r.classList.contains('is-destructive') && r.textContent)([...document.querySelectorAll('.page .row')].pop())"), "Entfernen");
await check("... below the switch the notice that the terms of its source are unclear", () => page.js("String([...document.querySelectorAll('.page .note')].some(n => n.textContent.includes('eigene Verantwortung')))"), "true");
await page.pressSelector(".bar-button");

// ----- Anordnung -----
await check("heading Anordnung with its three rows", async () => [(await page.texts(".page .heading")).pop(), (await page.rows()).slice(-3).join("|")].join("#"), "Anordnung#Seite der Leiste|Große Fläche|Reihenfolge");
await check("the side as the frame holds it", () => page.js("[...document.querySelectorAll('.segments button')].map(b => b.textContent + ':' + b.getAttribute('aria-pressed')).join()"), "Links:false,Rechts:true");
await page.press("Links");
await check("Links: chosen at once and in the frame", async () => [await page.js("document.querySelector('.segments button').getAttribute('aria-pressed')"), (await state()).layout.bar_side].join(), "true,left");
await page.press("Rechts");
await check("Rechts again", async () => (await state()).layout.bar_side, "right");

await check("Große Fläche shows Fotos", async () => (await page.row("Große Fläche")).value, "Fotos");
await page.press("Große Fläche");
const large = ["Fotos", ...service.plugins.filter(entry => entry.has_detail).map(entry => entry.name)];
await check("the list offers the photos and every plugin with a large view", () => page.rows(), rows => rows.join("|") === large.join("|"));
await page.press(names.weather);
await check("a widget is chosen at once and in the frame", async () => [(await page.row(names.weather)).checked, (await state()).layout.main].join(), "true,weather");
await page.pressSelector(".bar-button");
await check("back on Widgets the row names it", async () => (await page.row("Große Fläche")).value, names.weather);
await post("/api/v2/settings", { main: "photos" });
await check("changed from elsewhere: the row follows", async () => (await page.row("Große Fläche")).value, "Fotos");

await page.press("Reihenfolge");
const order = async () => (await state()).plugins.map(entry => entry.name);
const start = await order();
await check("Reihenfolge lists every plugin in the order of the frame", () => page.rows(), rows => rows.join("|") === start.join("|"));
await page.step(start[0], +1);
await check("a step down: second in the frame", order, now => now[1] === start[0] && now[0] === start[1]);
await page.step(start[0], -1);
await check("a step up: first again", order, now => now.join() === start.join());
await page.step(start[2], -1, { after: 0 });
await page.step(start[2], -1);
// Until the frame has answered the page: its answer after the order set from elsewhere below
// would put the page's order in its place.
await page.until("!window.aludra.busy('move-plugin')");
await ok("a quick second tap on the moving row does not move another one twice", (await order()).filter(name => name === start[2]).length === 1);
await post("/api/v2/plugins/" + service.plugins[2].id, { position: 2 });
await check("the order set from elsewhere shows", () => page.rows(), rows => rows.join("|") === start.join("|"));

await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
