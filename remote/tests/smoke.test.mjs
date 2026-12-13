// browsers: chrome safari
// variants: phone
// A short walk through the page as most people meet it, the same in headless Chrome
// (./check remote) and in Safari (remote/tools/safari_check.py): pairing with the code and by the
// QR code of the frame, the sections and the back and forward buttons, the clock of "Allgemein",
// one photo, the page of a plugin with a text and a secret, the Wi-Fi list, the question about
// place names. It uses only what lib/browser.mjs offers in both browsers. The other files test
// each part in depth.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { api, BROWSER, openPage, PHOTOS, plugin, post, REMOTE, state, VARIANT } from "./lib/browser.mjs";

const page = await openPage(VARIANT || "phone");
const narrow = page.kind !== "desktop";
const nothingSideways = name => check(`${name}: nothing is wider than the window`, () => page.sideways(), list => list.length === 0);
console.log(`(in ${BROWSER})`);

// ----- Pairing -----
const pairing = async () => (await api("/api/v2/state")).pairing;
const message = () => page.text(".pairing .note[role]");
const left = () => page.text(".pairing .pairing-left");
await page.unpair();
await page.navigate(REMOTE, { settle: 0 });
await check("an unknown browser is asked for the code", () => page.text(".pairing .large-title"), "Mit Aludra koppeln");
await check("the frame shows a code of six digits", async () => (await pairing()).code, shown => /^[0-9]{6}$/.test(shown || ""));
await check("the page says where the code is", message, "Der Code steht jetzt auf dem Bildschirm des Geräts.");
const first = await page.until(`(e => e && /^Er gilt noch \\d:\\d\\d\\.$/.test(e.textContent) && e.textContent)(document.querySelector(".pairing .pairing-left"))`);
await check("the countdown starts at two minutes", first, text => /^Er gilt noch (2:00|1:5[0-9])\.$/.test(text || ""));
await check("... and counts down", left, text => Boolean(text) && text !== first, { timeout: 4000 });
await nothingSideways("pairing");
const { code } = await pairing();
await page.type("Code", String((Number(code) + 1) % 1000000).padStart(6, "0"));
await page.press("Koppeln");
await check("a wrong code says how many tries are left", message, "Der Code stimmt nicht. Noch 4 Versuche.");
await page.type("Code", code);
await page.key("Enter");
await check("the right code, sent with Enter, opens the settings", () => page.count(".sidebar"), 1, { timeout: 8000 });

// ----- Pairing by the QR code of the frame: the address a camera opens -----
await page.unpair();
const link = await post("/api/v2/pairing/link", {});
await page.navigate("about:blank", { settle: 0 });
await page.navigate(`${REMOTE}#pair=${link.token}`, { settle: 0 });
await check("opened by the QR code of the frame, the settings come without a code", () => page.count(".sidebar"), 1, { timeout: 8000 });
await check("... the token has left the address", () => page.js("location.href.includes('pair=')"), false);
await check("... and the frame has closed its QR code", async () => (await pairing()).link, false);
// The page shown before may have asked for a code when it lost its cookie.
await post("/api/v2/pairing/cancel", {});

// ----- Sections, back and forward, the clock of Allgemein -----
const clock = /^\d\d\.\d\d\.20\d\d, \d\d:\d\d Uhr$/;
await page.press("Allgemein", { within: ".sidebar a" });
await check("Allgemein opens", () => page.title(), "Allgemein");
await check("... and shows the clock of the frame", async () => (await page.row("Datum und Uhrzeit")).value, value => clock.test(value || ""));
// Where both do not fit in one line, the value stands below the name and the name stays whole.
const clockRow = () => page.js(`(row => { const range = document.createRange(); range.selectNodeContents(row.querySelector(".row-name").firstChild);
  const name = range.getBoundingClientRect(), value = row.querySelector(".row-value").getBoundingClientRect();
  return [new Set([...range.getClientRects()].map(r => Math.round(r.top))).size, value.top >= name.bottom - 1 ? "below" : value.left >= name.right ? "beside" : "over"].join(); })([...document.querySelectorAll(".page .row")].find(r => r.querySelector(".row-name").firstChild.textContent === "Datum und Uhrzeit"))`);
await check("the name of the clock row is not broken: its value stands next to it or, without room, below it", clockRow, found => found === "1,beside" || (narrow && found === "1,below"));
await nothingSideways("Allgemein");
await page.press("Datum und Uhrzeit");
await check("the clock can be set part by part", () => page.rows(), rows => ["Stunde", "Minute", "Tag", "Monat", "Jahr"].every(name => rows.includes(name)));
const hour = Number((await page.row("Stunde")).value);
await page.step("Stunde", +1);
await check("a step moves the hour", async () => Number((await page.row("Stunde")).value), (hour + 1) % 24);
await page.back();
await check("the back button of the browser leads back to Allgemein", () => page.title(), "Allgemein");
await page.forward();
await check("... and forward again to the clock", () => page.title(), "Datum und Uhrzeit");
await page.key("Escape");
await check("Escape leads back", () => page.title(), "Allgemein");
if (narrow) {
  await page.back();
  await check("phone: back at the list of the sections", () => page.path(), "");
}

// ----- One photo -----
const inDevice = async () => (await api("/api/v2/photos")).photos.filter(entry => entry.source === "internal").length;
await page.press("Fotos", { within: ".sidebar a" });
await check("Fotos opens with what the slideshow holds", async () => (await page.row("Im Gerät")).value, "0 Fotos");
await page.chooseFiles([`${PHOTOS}/bild1.jpg`]);
await check("a photo chosen is sent and told", () => page.text(".page .note[role]"), "1 Foto hinzugefügt.", { timeout: 20000 });
await check("... and counted", async () => [(await page.row("Im Gerät")).value, await inDevice()].join(), "1 Foto,1");
await nothingSideways("Fotos");
await page.press("Im Gerät");
await check("... and shown in the grid with its thumbnail", () => page.js("[...document.querySelectorAll('.photo img')].filter(i => i.complete && i.naturalWidth > 0).length"), 1);
await page.press("Foto 1");
await page.press("Beschriften");
await check("the photo chosen can be captioned", () => page.title(), "1 Foto beschriften");
const dayHint = () => page.js("(hint => hint ? (box => [hint.textContent, box.width > 40 && box.height > 10, getComputedStyle(hint).color === (probe => { probe.style.color = 'var(--color-placeholder)'; hint.appendChild(probe); const grey = getComputedStyle(probe).color; probe.remove(); return grey; })(document.createElement('i'))].join())(hint.getBoundingClientRect()) : 'none')(document.querySelector('.page .field-placeholder'))");
await check("the empty field for the day says what to do, in the grey of a placeholder", dayHint, "Datum wählen,true,true");
await page.js("(i => { i.value = '2024-05-06'; i.dispatchEvent(new Event('input', {bubbles: true})); })(document.querySelector('.page input[type=date]'))");
await check("... until a day is chosen", dayHint, "none");
await page.press("Übernehmen");
await check("the caption is stored for this photo", async () => [await page.title(), (await api("/api/v2/photos")).photos.filter(entry => entry.day === "2024-05-06").length].join(), "Fotos im Gerät,1");

// ----- The page of a plugin: a text and a secret -----
await post("/api/v2/plugins/every", { enabled: true });
await page.go("widgets/p:every");
await check("the page of a plugin: its top from the state, its settings from its description", async () => [await page.title(), await page.text(".page .primary"), (await page.row("Leitspruch")).value].join(), "Alles,Entfernen,Nicht festgelegt");
await nothingSideways("the plugin");
await page.press("Leitspruch");
await page.type("Leitspruch", "Hallo Welt");
await page.key("Enter");
await check("text: Enter saves and leads back", () => page.title(), "Alles");
await check("text: stored in the frame and shown in the row", async () => [(await plugin("every")).settings.motto, (await page.row("Leitspruch")).value].join(), "Hallo Welt,Hallo Welt");
await check("secret: missing", async () => (await page.row("Zugangsschlüssel")).value, "Fehlt");
await page.press("Zugangsschlüssel");
await check("secret: the field hides the characters", () => page.js("document.querySelector('.page input').type"), "password");
await page.type("Zugangsschlüssel", "geheim123");
await page.press("Zeichen anzeigen");
await check("secret: shown on request", () => page.js("(i => i.type + ':' + i.value)(document.querySelector('.page input'))"), "text:geheim123");
await page.press("Sichern");
await check("secret: stored, told, back on the page of the plugin", async () => [await page.title(), (await page.row("Zugangsschlüssel")).value].join("|"), "Alles|Gespeichert");
await check("secret: the state only says that one is stored", async () => (await plugin("every")).settings.token, true);
const secretSent = (await page.requestsTo("/api/v2/plugins/every", "POST")).filter(request => request.body.includes("geheim123"));
await ok("secret: sent to the frame once", secretSent.length === 1, secretSent.length);

// ----- The Wi-Fi list (imitated: the test machine has no Wi-Fi the frame could use) -----
const NETWORKS = [
  { ssid: "Beispielnetz", signal: 71, secured: true, known: true },
  { ssid: "Gastnetz", signal: 95, secured: true, known: false },
  { ssid: "Leseecke", signal: 50, secured: false, known: false },
];
const WIFI_BEFORE = `async path => (path.endsWith("/api/v2/wifi/networks") ? {body: {networks: ${JSON.stringify(NETWORKS)}}} : undefined)`;
const WIFI_AFTER = `(path, json) => {
  if (!json || !json.device) return undefined;
  json.device.wifi = {present: true, connected: true, ssid: "Beispielnetz", signal: 71, address: "192.168.0.42",
    known: [{ssid: "Beispielnetz", secured: true, hidden: false, last_connected: 1795600000, current: true}]};
  return json;
}`;
await page.fake({ before: WIFI_BEFORE, after: WIFI_AFTER });
await page.load("wifi");
await check("WLAN: the network of the frame on top", () => page.text(".page .group .row .row-name"), "Beispielnetz");
await check("... then the networks in reach", () => page.js("[...document.querySelectorAll('.page .group')[1].querySelectorAll('.row .row-name')].map(e => e.textContent).join()"), "Gastnetz,Leseecke");
await nothingSideways("WLAN");
await page.press("Gastnetz, gesichert");
await check("a secured network asks for its password", async () => [await page.title(), await page.js("document.querySelector('.page input').type")].join(), "Gastnetz,password");
await page.back();
await check("... and back to the list", () => page.title(), "WLAN");

// ----- The question about place names (imitated: the photos of the test have no position) -----
const ASKING = `(path, json) => {
  if (!path.endsWith("/api/v2/state") || !json || window.placeNamesAnswered) return undefined;
  json.slideshow.place_names.ask = true;
  return json;
}`;
const ANSWERED = `(path, method) => { if (method === "POST" && path.endsWith("/api/v2/settings")) window.placeNamesAnswered = true; }`;
await page.fake({ before: ANSWERED, after: ASKING });
await page.load();
await check("the frame asks about place names", () => page.text(".dialog-title"), "Ortsnamen anzeigen?");
await page.press("Erlauben", { within: "button" });
await check("Erlauben switches the lookup on", async () => (await state()).slideshow.place_names.enabled, true);
await check("... and the question is gone", () => page.count(".dialog"), 0);
await page.fake(null);

await check("no errors in the page", () => page.pageErrors(), errors => errors.length === 0);
await finish(page);
