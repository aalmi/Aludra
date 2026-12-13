// variants: phone desktop
// What the terms of the sources ask of the page (docs/data-sources.md): the place names of the photos
// can be switched off and asked elsewhere, and the sources are named where their data are shown.
// The same as on the tablet (display/tests/logic/tst_settings_sources.qml).
import { check, finish } from "../../tests/lib/checks.mjs";
import { ask, openPage, post, state, VARIANT } from "./lib/page.mjs";

const OWN_SERVICE = "https://orte.example.org/reverse";
const placeNames = async () => (await state()).slideshow.place_names;
const notes = () => page.texts(".page .note");

await post("/api/v2/settings", { place_names: true, place_names_service: "" });
const page = await openPage(VARIANT, { path: "slideshow" });

// ----- Ortsnamen der Fotos -----
await check("Diashow has a row Ortsnamen that says they are looked up", async () => (await page.row("Ortsnamen")).value, "Ein");
await page.press("Ortsnamen");
await check("its page: the switch is on, the service is the public one", async () => [await page.title(), (await page.row("Ortsnamen nachschlagen")).checked, (await page.row("Dienst")).value].join("|"), "Ortsnamen|true|OpenStreetMap");
await check("the rules of the public service are named", notes, list => list.some(note => note.includes("operations.osmfoundation.org/policies/nominatim")));
await check("OpenStreetMap is named as the source of the names", notes, list => list[list.length - 1] === "Ortsnamen: © OpenStreetMap-Mitwirkende, Open Database License (openstreetmap.org/copyright)");
await check("what is sent is said", notes, list => list[0].includes("auf etwa einen Kilometer gerundete Aufnahmeposition"));

await page.press("Dienst");
await check("Dienst: a page with a field, empty for the public service", async () => [await page.title(), await page.js("document.querySelector('.page input').value")].join("|"), "Dienst|");
await page.type("Dienst", "orte.example.org");
await page.press("Sichern");
await check("an address the frame refuses stands below the field, the page stays", async () => [await page.text(".page .note.is-failed"), await page.title()].join("|"), "Diese Angabe passt nicht.|Dienst");
await page.type("Dienst", OWN_SERVICE);
await page.key("Enter");
await check("a good address is stored and leads back", async () => [await page.title(), (await placeNames()).service].join("|"), `Ortsnamen|${OWN_SERVICE}`);
await check("the row names the host of the service", async () => (await page.row("Dienst")).value, "orte.example.org");
await page.press("Dienst");
await check("the field starts with the stored address", () => page.js("document.querySelector('.page input').value"), OWN_SERVICE);
await page.type("Dienst", "");
await page.press("Sichern");
await check("an empty field is the public service again", async () => [(await placeNames()).service, (await page.row("Dienst")).value].join("|"), "|OpenStreetMap");

await page.press("Ortsnamen nachschlagen");
await check("switched off: at once and in the frame", async () => [(await page.row("Ortsnamen nachschlagen")).checked, (await placeNames()).enabled].join(), "false,false");
await check("... the service is of no concern then, the source of the known names stays", async () => [(await page.rows()).join("|"), (await notes()).length].join("#"), "Ortsnamen nachschlagen#2");
await page.pressSelector(".bar-button");
await check("Diashow says Aus", async () => (await page.row("Ortsnamen")).value, "Aus");
await post("/api/v2/settings", { place_names: true });
await check("switched on from elsewhere: the row follows", async () => (await page.row("Ortsnamen")).value, "Ein");

// ----- Ortssuche -----
await page.go("widgets/p:weather/frame-place");
await check("the place search shows no source before there are hits", notes, list => list.length === 0);
await page.type("Stadt oder Ort", "Ber");
await check("with hits their source is named below them", notes, list => list.join() === "Ortsdaten: GeoNames (CC BY 4.0), über Open-Meteo.com", { timeout: 8000 });
await check("... with links that open next to the page", () => page.js("[...document.querySelectorAll('.page .note a')].map(a => [a.textContent, a.href, a.target, a.rel].join(' ')).join('|')"), "GeoNames https://www.geonames.org/ _blank noopener noreferrer|Open-Meteo.com https://open-meteo.com/ _blank noopener noreferrer");
await check("the source stands below the hits", () => page.js("document.querySelector('.page .note').getBoundingClientRect().top > [...document.querySelectorAll('.page .row')].pop().getBoundingClientRect().bottom - 1"), true);
await page.type("Stadt oder Ort", "x");
await page.press("Suchen");
await check("no hits, no source", async () => [(await notes()).length, await page.text(".page .status")].join("|"), "0|Bitte mindestens zwei Buchstaben eintippen.");

// ----- Lizenzen und Quellen -----
await page.go("general");
await page.press("Lizenzen und Quellen");
const headings = () => page.texts(".page .heading");
await check("Allgemein leads to the page with three groups", async () => [await page.title(), (await headings()).join("|")].join("#"), "Lizenzen und Quellen#Software|Daten des Geräts|Daten der Widgets");
const about = await (await ask(`/api/v2/about`)).json();
const said = about.groups.flatMap(entry => entry.rows.map(part => `${part.title}/${part.text}`));
await check("every row says what the service says: name and text below", () => page.js("[...document.querySelectorAll('.page .row')].map(r => r.querySelector('.row-name').firstChild.textContent + '/' + r.querySelector('.row-subtitle').textContent)"), rows => rows.join("|") === said.join("|") && rows.length > 10);
await check("Qt and its licence are named", async () => (await page.row("Qt 6")).subtitle, text => text.includes("GNU Lesser General Public License, Version 3"));
await check("OpenStreetMap is named, its row leads to the licence, next to the page", () => page.js("(a => [a.localName, a.href, a.target, a.rel].join(' '))([...document.querySelectorAll('.page .row')].find(r => r.textContent.startsWith('OpenStreetMap')))"), "a https://www.openstreetmap.org/copyright _blank noopener noreferrer");
await check("a part without an address is no link", async () => (await page.row("Firmware")).tag, "div");
// Several plugins may name the same source, so the row is found by what it says, not by its place.
await check("the source of the weather comes from the description of the plugin", () => page.js("[...document.querySelectorAll('.page .row-subtitle')].map(line => line.textContent)"), lines => lines.includes("Wetter: Vorhersage · CC BY 4.0 · open-meteo.com"));
await check("the notes below the groups", notes, list => list.length === 2 && list[0].includes("/usr/share/common-licenses"));
await page.pressSelector(".bar-button");
await check("back leads to Allgemein", () => page.title(), "Allgemein");

await check("nothing is wider than the window", page.sideways, list => list.length === 0);
await page.fake({ before: '(path) => (path.endsWith("/api/v2/about") ? { status: 500, body: {} } : undefined)' });
await page.load("general/about");
await check("a frame that fails to answer is told in place of the groups", () => page.js("(s => s && [s.textContent.trim(), s.classList.contains('is-failed'), document.querySelectorAll('.page .group').length].join('|'))(document.querySelector('.page .status'))"), "Im Gerät ist ein Fehler aufgetreten. Bitte noch einmal versuchen.|true|0");

await check("nothing is wider than the window", page.sideways, list => list.length === 0);
await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
