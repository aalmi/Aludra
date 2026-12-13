// variants: phone desktop
// The settings on the page of a plugin are generated from its description alone: the test plugin `every`
// (display/tests/plugins/every, shared with the tests of the tablet) has a setting of every
// type. Each must be shown in its form and reach the service. Above them stand the top of the
// page and where the plugin runs (widgets_detail.test.mjs).
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { openPage, plugin, post, state, VARIANT } from "./lib/page.mjs";

await post("/api/v2/plugins/every", { enabled: true });
const page = await openPage(VARIANT, { path: "widgets/p:every" });
const settings = async () => (await plugin("every")).settings;
const back = () => page.pressSelector(".bar-button");
const statusText = () => page.text(".page .status");
const search = async text => {
  await page.type((await page.js("document.querySelector('.search input').placeholder")), text);
};

await check("title and top carry the name of the plugin, the main button removes it", async () => [await page.title(), await page.text(".widget-head-name"), await page.text(".page .primary")].join(), "Alles,Alles,Entfernen");
await check("below it: the summary", () => page.text(".widget-summary"), "Ein Widget mit jeder Art von Einstellung.");
await check("one part per setting, in the order of the description, after the place of the frame", () => page.rows(), rows =>
  rows.join("|") === "Länder|Dein Rahmen|Ort|Leitspruch|Zeilen|Kompakt|Einheit|Rot|Gelb|Blau|Grün|Monat|Heimatort|Straße|Hinzufügen|Zugangsschlüssel|Beginn|Geburtstag|Hinzufügen");
await check("the place of the frame, because the plugin uses it", async () => (await page.row("Ort")).value, "Berlin");
await check("... with the sentence whom it concerns", () => page.texts(".page .note"), notes => notes.includes("Der Ort gilt für alle Widgets, die einen brauchen."));

// text: a row that leads to a page with a field
await check("text: the row says that nothing is set, the hint stands below", async () => [(await page.row("Leitspruch")).value, (await page.texts(".page .note")).includes("Nur Buchstaben.")].join(), "Nicht festgelegt,true");
await page.press("Leitspruch");
await check("text: a page with the label as title and placeholder", async () => [await page.title(), await page.js("document.querySelector('.page input').placeholder")].join(), "Leitspruch,Leitspruch");
if (VARIANT === "desktop") await check("computer: the field has the focus", () => page.js("document.activeElement === document.querySelector('.page input')"), true);
await page.type("Leitspruch", "123");
await page.press("Sichern");
await check("text: what the service refuses stands below the field, the page stays", async () => [await page.text(".page .note.is-failed"), await page.title()].join("|"), "Diese Angabe passt nicht.|Leitspruch");
await page.type("Leitspruch", "Hallo Welt");
await page.key("Enter");
await check("text: Enter saves and leads back", () => page.title(), "Alles");
await check("text: stored in the frame and shown in the row", async () => [(await settings()).motto, (await page.row("Leitspruch")).value].join(), "Hallo Welt,Hallo Welt");
await page.press("Leitspruch");
await check("text: the field starts with the stored value", () => page.js("document.querySelector('.page input').value"), "Hallo Welt");
await back();

// number: the number and a stepper within the limits
await check("number: shows the value", async () => (await page.row("Zeilen")).value, "3");
await page.step("Zeilen", +1);
await page.step("Zeilen", +1);
await check("number: two steps up, stored", async () => [(await page.row("Zeilen")).value, (await settings()).rows].join(), "5,5");
await check("number: at the upper limit the field is pale", () => page.js("[...document.querySelectorAll('.stepper button')].map(b => b.disabled).join()"), "false,true");
await page.step("Zeilen", +1);
for (let step = 0; step < 4; step += 1) await page.step("Zeilen", -1);
await check("number: never beyond the limits", async () => [(await page.row("Zeilen")).value, (await settings()).rows].join(), "1,1");
await check("number: the fields are named", () => page.js("[...document.querySelectorAll('.stepper button')].map(b => b.getAttribute('aria-label')).join()"), "Zeilen verringern,Zeilen erhöhen");

// switch
await page.press("Kompakt");
await check("switch: on at once and in the frame", async () => [(await page.row("Kompakt")).checked, (await settings()).compact].join(), "true,true");

// choice with two options: both next to each other
await check("choice of two: a segmented control with the labels of the description", () => page.texts(".segments button"), labels => labels.join() === "Metrisch,Imperial");
await page.press("Imperial");
await check("choice of two: stored by its value", async () => (await settings()).unit, "imperial");

// choice with up to eight options: a list with a check mark under a heading
await check("choice of four: heading and list, the stored one checked", async () => [(await page.texts(".page .heading")).join(), (await page.row("Rot")).checked].join("|"), "Wo es läuft,Farbe,Meine Werte,Anlässe|true");
await page.press("Blau");
await check("choice of four: the check mark moves, the frame follows", async () => [(await page.row("Blau")).checked, (await page.row("Rot")).checked, (await settings()).colour].join(), "true,false,Blau");

// choice with more options: a row that leads to the list
await check("choice of ten: a row with the chosen option", async () => (await page.row("Monat")).value, "Januar");
await page.press("Monat");
await check("choice of ten: its own page lists all options", async () => [await page.title(), (await page.rows()).length].join(), "Monat,10");
await page.press("März");
await check("choice of ten: chosen and stored", async () => [(await page.row("März")).checked, (await settings()).month].join(), "true,März");
await back();
await check("choice of ten: the row follows", async () => (await page.row("Monat")).value, "März");

// place: the search for places
await check("place: nothing chosen yet", async () => (await page.row("Heimatort")).value, "Nicht festgelegt");
await page.press("Heimatort");
await check("place: search page with hint", async () => [await page.title(), await page.js("document.querySelector('.search input').placeholder"), await statusText()].join("|"), "Heimatort|Stadt oder Ort|Stadt oder Ort eintippen und suchen.");
await search("Ber");
await check("place: searches by itself a moment after typing; hits with region below", () => page.js("[...document.querySelectorAll('.page .row')].map(r => r.querySelector('.row-name').firstChild.textContent + '/' + (r.querySelector('.row-subtitle') || {}).textContent).join()"), "Ber/Musterland, Deutschland,Ber-Nord/Musterland, Deutschland");
await page.press("Ber-Nord");
await check("place: the choice leads back and is stored with its coordinates", async () => [await page.title(), (await page.row("Heimatort")).value, JSON.stringify((await settings()).home)].join("|"), 'Alles|Ber-Nord|{"name":"Ber-Nord","lat":50.1,"lon":10.1}');

// search with one hit
await check("search: nothing chosen yet", async () => (await page.row("Straße")).value, "Nicht gewählt");
await page.press("Straße");
await check("search: the label is title and placeholder, a hint tells what to do", async () => [await page.title(), await page.js("document.querySelector('.search input').placeholder"), await statusText()].join("|"), "Straße|Straße|Die ersten Buchstaben eintippen.");
await search("a");
await page.press("Suchen");
await check("search: too short a text, asked for by hand, is told", statusText, "Bitte mindestens zwei Buchstaben eintippen.");
await search("xyz");
await check("search: nothing found", statusText, "Dazu wurde nichts gefunden.");
await search("setup");
await check("search: what the plugin lacks is told in its own words", statusText, "Bitte zuerst den Zugangsschlüssel eintragen.");
await search("offline");
await check("search: a source out of reach is told", statusText, "Die Suche braucht eine Internetverbindung.");
await search("markt");
await check("search: hits in one line each", () => page.rows(), rows => rows.join("|") === "Markt Energie|Markt Logistik");
await page.press("Markt Logistik");
await check("search: the choice leads back and is stored", async () => [(await page.row("Straße")).value, JSON.stringify((await settings()).street)].join("|"), 'Markt Logistik|{"value":"MARK2","label":"Markt Logistik"}');
await page.press("Straße");
await search("markt");
await check("search: the stored hit carries the check mark", async () => (await page.row("Markt Logistik")).checked, "true");
await check("search: a chosen hit can be taken back, in the colour of a warning", async () => (await page.row("Auswahl aufheben")).kind, kind => kind.includes("is-destructive"));
await page.press("Auswahl aufheben");
await check("search: taking it back leads back and empties the setting", async () => [(await page.row("Straße")).value, JSON.stringify((await settings()).street)].join("|"), "Nicht gewählt|null");
await page.press("Straße");
await check("search: nothing chosen, nothing to take back", async () => (await page.rows()).includes("Auswahl aufheben"), false);
await back();

// search with several hits: entries with "Entfernen" and "Hinzufügen"
for (const [query, hit] of [["sonne", "Sonne Energie"], ["wind", "Wind Energie"], ["wasser", "Wasser Logistik"]]) {
  await page.press("Hinzufügen");
  await search(query);
  await check(`list: hits for "${query}" with their value below`, () => page.text(".page .row .row-subtitle"), query.slice(0, 4).toUpperCase());
  await page.press(hit);
  await check(`list: "${hit}" added, told in the notice`, async () => [await page.title(), await page.notice()].join("|"), `Alles|${hit} hinzugefügt.`);
}
await check("list: three entries with name, value below (show_value) and Entfernen", async () => [JSON.stringify((await settings()).shares.map(hit => hit.value)), (await page.row("Sonne Energie")).subtitle, await page.count(".page .text-button")].join("|"), '["SONN","WIND","WASS2"]|SONN|3');
await check("list: full, so Hinzufügen is pale", async () => (await page.row("Hinzufügen")).off, true);
await page.press("Wind Energie entfernen");
await check("list: an entry is removed, Hinzufügen is back", async () => [JSON.stringify((await settings()).shares.map(hit => hit.value)), (await page.row("Hinzufügen")).off].join("|"), '["SONN","WASS2"]|false');

// secret: never shown, only whether one is stored
await check("secret: missing", async () => (await page.row("Zugangsschlüssel")).value, "Fehlt");
await page.press("Zugangsschlüssel");
await check("secret: the field hides the characters", () => page.js("document.querySelector('.page input').type"), "password");
await check("secret: nothing stored, nothing to remove", async () => (await page.rows()).includes("Entfernen"), false);
await page.type("Zugangsschlüssel", "geheim123");
await page.press("Zeichen anzeigen");
await check("secret: shown on request", () => page.js("(i => i.type + ':' + i.value)(document.querySelector('.page input'))"), "text:geheim123");
await page.pressTwice("Sichern");
await check("secret: stored, told in the notice, back on the page of the plugin", async () => [await page.title(), await page.notice(), (await page.row("Zugangsschlüssel")).value].join("|"), "Alles|Gespeichert.|Gespeichert");
await check("secret: the state only says that one is stored", async () => (await settings()).token, true);
await page.press("Zugangsschlüssel");
await check("secret: the page says so and shows no value", async () => [await page.js("document.querySelector('.page input').value"), (await page.texts(".page .note")).join()].join("|"), "|Ein Wert ist gespeichert. Zum Ändern einen neuen eintragen.");
const secretPosts = () => page.requestsTo("/api/v2/plugins/every", "POST").length;
const postsBefore = secretPosts();
await page.press("Sichern");
await check("secret: Sichern with an empty field goes back, the stored one stays", async () => [await page.title(), (await page.row("Zugangsschlüssel")).value, (await settings()).token].join("|"), "Alles|Gespeichert|true");
await ok("... and nothing was sent", secretPosts() === postsBefore, secretPosts() - postsBefore);
await page.press("Zugangsschlüssel");
await check("secret: a stored one can be removed, below Sichern, in the colour of a warning", async () => [(await page.rows()).at(-1), (await page.row("Entfernen")).kind].join("|"), text => text.startsWith("Entfernen|") && text.includes("is-destructive"));
await page.press("Entfernen");
await check("secret: removing asks first", async () => [await page.text(".dialog-title"), await page.text(".dialog-text"), (await page.texts(".dialog button")).join("/")].join("|"), "Schlüssel entfernen?|Das Plugin kann danach keine Daten mehr abrufen, bis ein neuer eingetragen ist.|Abbrechen/Entfernen");
await check("... confirmed in the colour of a warning", () => page.js("document.querySelector('.dialog button:last-child').className"), "is-destructive");
const postsAsked = secretPosts();
await page.press("Abbrechen");
await check("secret: Abbrechen keeps it and the page", async () => [await page.title(), (await settings()).token].join("|"), "Zugangsschlüssel|true");
await ok("... and nothing was sent", secretPosts() === postsAsked, secretPosts() - postsAsked);
await page.press("Entfernen");
await page.press("Entfernen", { within: ".dialog button" });
await check("secret: removing deletes it and leads back, the row says Fehlt", async () => [await page.title(), (await settings()).token, (await page.row("Zugangsschlüssel")).value].join("|"), "Alles|false|Fehlt");
const lastPost = page.requestsTo("/api/v2/plugins/every", "POST").at(-1).body;
await ok("... by sending an empty one", JSON.parse(lastPost).settings.token === "", lastPost);

// the place of the frame, reached from the page of a plugin
await page.press("Ort");
await search("Kiel");
await page.press("Kiel");
await check("the place of the frame is changed for all", async () => [(await state()).context.place.name, (await page.row("Ort")).value].join(), "Kiel,Kiel");

// a change from elsewhere and switching off
await post("/api/v2/plugins/every", { settings: { rows: 4, unit: "metric" } });
await check("changes from elsewhere show without a reload", async () => [(await page.row("Zeilen")).value, await page.js("document.querySelector('.segments [aria-pressed=true]').textContent")].join(), "4,Metrisch");
await page.press("Entfernen");
await check("switched off: only where it runs is left", () => page.rows(), rows => rows.join() === "Länder,Dein Rahmen");
await check("... the settings are kept by the frame", async () => (await settings()).motto, "Hallo Welt");

await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
