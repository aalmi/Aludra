// variants: phone desktop
// Section "Allgemein": what the device says about itself, setting
// the clock, the diagnosis report, restarting and switching off (the country has its own test,
// country.test.mjs). Battery, address and build
// date are imitated in the page (the test machine has none). The frame's clock runs in Berlin.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { openPage, post, VARIANT } from "./lib/page.mjs";

// 24 June 2026, 10:09 in Berlin, whatever the clock of the test machine says.
const FRAME_NOW = Date.UTC(2026, 5, 24, 8, 9, 30) / 1000;
const AFTER = `(path, json) => {
  if (!json || !json.device) return undefined;
  const fake = window.deviceFake || (window.deviceFake = {battery: {percent: 100, charging: true}, synchronised: true, address: "192.168.0.42", software: "2026-06-01"});
  // The real service names its start. Its time is moved to an hour before the imitated now.
  const start = json.device.last_start && {...json.device.last_start, at: ${FRAME_NOW} - 3600, previous_end: fake.previousEnd || json.device.last_start.previous_end};
  Object.assign(json.device, {battery: fake.battery, clock_synchronised: fake.synchronised, software: fake.software, last_start: start});
  Object.assign(json.device.wifi, {present: true, connected: Boolean(fake.address), ssid: "Beispielnetz", address: fake.address});
  json.time = {now: ${FRAME_NOW}, zone: "Europe/Berlin", offset_s: 7200};
  return json;
}`;
const page = await openPage(VARIANT, { path: "general", fake: { after: AFTER } });
const values = () => page.js("[...document.querySelectorAll('.page .row')].filter(r => r.querySelector('.row-value')).map(r => r.querySelector('.row-name').firstChild.textContent + ': ' + r.querySelector('.row-value').textContent).join(' | ')");
// A change of the real state makes the page ask again and see what is imitated.
let flip = true;
const nudge = () => post("/api/v2/settings", { shuffle: (flip = !flip) });

await check("the device about itself", values, text => /^Adresse im WLAN: http:\/\/192\.168\.0\.42 \| Akku: 100 % \| Freier Speicher: [\d,]+ (GB|MB) \| Softwareversion: 01\.06\.2026 \| Letzter Neustart: 24\.06\.2026, 09:09 Uhr \| Sprache: Deutsch \| Datum und Uhrzeit: 24\.06\.2026, 10:09 Uhr \| Land und Region: Deutschland$/.test(text));
await check("the start of the service in test mode is its first", async () => (await page.row("Letzter Neustart")).subtitle, "Erster Start");
await page.js("window.deviceFake.previousEnd = 'unexpected'");
await nudge();
await check("an end without a record is told as such", async () => (await page.row("Letzter Neustart")).subtitle, "Unerwartet aus: Absturz oder Stromausfall");
await check("the sentence about the address", () => page.text(".page .note"), text => text.startsWith("Unter dieser Adresse lassen sich die Einstellungen und Fotos"));
await check("the clock says that it is set by itself", async () => (await page.row("Datum und Uhrzeit")).subtitle, "Wird über das WLAN automatisch gestellt");
await page.js("Object.assign(window.deviceFake, {battery: {percent: 64, charging: false}, synchronised: false, address: null, software: ''})");
await nudge();
await check("without Wi-Fi, on battery, build date unknown", values, text => text.startsWith("Adresse im WLAN: Nicht verbunden | Akku: 64 %, lädt nicht | Freier Speicher: ") && !text.includes("Softwareversion"));
await check("... and the clock row has no second line", async () => (await page.row("Datum und Uhrzeit")).subtitle, "");
await page.js("window.deviceFake.battery = null");
await nudge();
await check("a device without a battery: no row for it", values, text => !text.includes("Akku"));

// ----- Warnings of the battery: a notice that stands until the frame takes the warning back -----
const warn = async (battery, expected, name) => {
  await page.js(`window.deviceFake.battery = ${JSON.stringify(battery)}`);
  await nudge();
  await check(name, () => page.notice(), expected);
};
await warn({ percent: 12, charging: false, warning: "low" }, "Akku bei 12 %. Bitte das Netzteil anschließen.", "battery low: the notice says what to do");
await page.js("window.aludra.overlay.notify('Gespeichert.')");
await check("... a passing notice goes before it", () => page.notice(), "Gespeichert.");
await check("... and it stands again after it", () => page.notice(), "Akku bei 12 %. Bitte das Netzteil anschließen.", { timeout: 8000 });
await warn({ percent: 40, charging: true, warning: "weak_charger" }, "Das Netzteil ist zu schwach: Der Akku wird trotz Kabel leerer.", "a charger too weak");
await warn({ percent: 4, charging: false, warning: "shutdown" }, "Akku fast leer. Aludra schaltet sich gleich aus.", "almost empty: the frame switches off");
await warn({ percent: 12, charging: true, warning: null }, "", "charging: the notice goes");
await warn({ percent: 12, charging: false, warning: "overheated" }, "", "a warning the page does not know: no notice");
await page.js("window.deviceFake.battery = null");
await nudge();
// Before anything is pressed: the row that goes moves the rows below it up, and a press that
// began on one of them would end on another.
await check("... and the row of the battery is gone again", values, text => !text.includes("Akku"));

// ----- Datum und Uhrzeit -----
await page.press("Datum und Uhrzeit");
const parts = () => page.js("[...document.querySelectorAll('.page .row')].filter(r => r.querySelector('.stepper-value')).map(r => r.querySelector('.row-name').textContent + '=' + r.querySelector('.stepper-value').textContent).join()");
await check("the page starts with the time of the frame, not of the browser", parts, "Stunde=10,Minute=09,Tag=24,Monat=Juni,Jahr=2026");
await check("without Wi-Fi the note says that the clock is set by hand", () => page.text(".page .note"), "Ohne WLAN stellst du die Uhr hier von Hand. Mit WLAN geschieht das automatisch.");
await check("every part has a named stepper", () => page.js("[...document.querySelectorAll('.stepper button')].map(b => b.getAttribute('aria-label')).slice(0, 4).join()"), "Stunde zurück,Stunde vor,Minute zurück,Minute vor");
for (let step = 0; step < 14; step += 1) await page.step("Stunde", +1, { after: 30 });
for (let step = 0; step < 10; step += 1) await page.step("Minute", -1, { after: 30 });
await check("hours and minutes run around", parts, text => text.startsWith("Stunde=00,Minute=59,"));
for (let step = 0; step < 7; step += 1) await page.step("Tag", +1, { after: 30 });
await check("the day runs around within the month (June has 30 days)", parts, text => text.includes("Tag=1,Monat=Juni"));
await page.step("Tag", -1);
await page.step("Monat", -1);
await page.step("Monat", -1);
await page.step("Monat", -1);
await page.step("Monat", -1);
await check("in a shorter month the day stays inside it (February 2026 has 28)", parts, text => text.includes("Tag=28,Monat=Februar,Jahr=2026"));
await page.step("Monat", -1);
await page.step("Monat", -1);
await check("the month runs around", parts, text => text.includes("Monat=Dezember"));
await page.step("Jahr", -1);
await page.step("Jahr", -1);
await check("the year runs from 2025 to 2099", parts, text => text.endsWith("Jahr=2099"));
await page.pressTwice("Übernehmen");
await check("Übernehmen sends the time the frame's clock shall show and leads back", async () => [await page.title(), page.requestsTo("/api/v2/clock", "POST").map(request => request.body).join()].join("|"), 'Allgemein|{"local":"2099-12-28T00:59"}');
await page.press("Datum und Uhrzeit");
await page.fake({ before: `(path, method) => (method === "POST" && path.endsWith("/api/v2/clock") ? {status: 400, body: {error: {code: "invalid_time", message: "Diese Uhrzeit ist ungültig."}}} : undefined)`, after: AFTER });
await page.load("general/date-time");
await page.press("Übernehmen");
await check("a time the frame refuses: its sentence above the button, the page stays", async () => [await page.text(".page .note.is-failed"), await page.title()].join("|"), "Diese Uhrzeit ist ungültig.|Datum und Uhrzeit");
await page.key("Escape");
await check("Escape leads back", () => page.title(), "Allgemein");

// ----- Zeitzone -----
await page.press("Datum und Uhrzeit");
await check("the time zone stands above the clock", async () => (await page.row("Zeitzone")).value, "Berlin");
await page.press("Zeitzone");
await check("first the regions; the one of the frame names its place", async () => (await page.row("Europa")).value, "Berlin");
await page.press("Amerika");
await check("then the places of the region, with the database's place names", async () => (await page.texts(".page [role=radio]")).includes("Buenos Aires"), true);
await page.press("New York");
await check("a place tapped becomes the time zone of the frame", () => page.requestsTo("/api/v2/settings", "POST").map(request => request.body).filter(body => body.includes("time_zone")).join(), '{"time_zone":"America/New_York"}');
await check("... and carries the check mark", () => page.text(".page [aria-checked=true]"), "New York");
await post("/api/v2/settings", { time_zone: "Europe/Berlin" });
await page.load("general");

// ----- Diagnosebericht -----
await check("the report: an action with a sentence what it does", async () => [(await page.row("Diagnosebericht schreiben")).kind.includes("is-action"), (await page.texts(".page .note")).some(note => note.startsWith("Schreibt einen Bericht"))].join(), "true,true");
await page.pressTwice("Diagnosebericht schreiben");
await check("asked for: the row is pale while the report is written", async () => (await page.row("Diagnosebericht schreiben")).off, true);
// The test machine has no program for the report: the frame says that it failed.
await check("the result is told (here: it could not be written)", () => page.text(".page .note.is-failed"), "Der Bericht ließ sich nicht schreiben. Ist eine SD-Karte oder ein USB-Stick eingesteckt?", { timeout: 15000 });
await check("... and the row works again", async () => (await page.row("Diagnosebericht schreiben")).off, false);
await ok("the double tap asked once", page.requestsTo("/api/v2/device", "POST").filter(request => request.body.includes("diagnosis")).length === 1);

// ----- Neu starten, Ausschalten -----
const dialog = async () => [await page.text(".dialog-title"), await page.text(".dialog-text"), (await page.texts(".dialog button")).join("/")].join("|");
const actions = name => page.requestsTo("/api/v2/device", "POST").filter(request => request.body.includes(name)).length;
await check("restart in the accent colour, switching off in the warning colour", async () => [(await page.row("Neu starten")).kind, (await page.row("Ausschalten")).kind].join("|"), "row is-action|row is-destructive");
await page.press("Neu starten");
await check("restart: the question", dialog, "Aludra neu starten?|Die Diashow ist in etwa einer Minute wieder da.|Abbrechen/Neu starten");
await page.press("Abbrechen");
await ok("Abbrechen: nothing is sent", actions("restart") === 0);
await page.timing({ pollWithoutStream: 400, shutdownMessage: 1500 });
await page.press("Neu starten");
await page.pressTwice("Neu starten", ".dialog button");
await check("confirmed: the box only says what the frame is doing", async () => [await page.text(".dialog-title"), await page.count(".dialog button")].join("|"), "Aludra startet neu …|0");
await ok("the frame was told once", actions("restart") === 1, actions("restart"));
await page.key("Escape");
await check("the box cannot be dismissed while the frame is away", () => page.count(".dialog"), 1);
await page.offline(true);
await check("the frame is away (no answers)", () => page.js("window.aludra.connection.answering"), false, { timeout: 15000 });
await page.offline(false);
await check("when the frame answers again the box closes by itself", () => page.count(".dialog"), 0, { timeout: 15000 });

await page.press("Ausschalten");
await check("switching off: the question", dialog, "Aludra ausschalten?|Zum Einschalten später den Knopf am Tablet drücken.|Abbrechen/Ausschalten");
await page.press("Ausschalten", { within: ".dialog button" });
await check("confirmed: the box says so", async () => [await page.text(".dialog-title"), actions("shutdown")].join("|"), "Aludra schaltet sich aus …|1");
await check("... and gives the page back after a while", () => page.count(".dialog"), 0);

await check("no errors in the page", page.errors.filter(error => !error.includes("ERR_INTERNET_DISCONNECTED")), errors => errors.length === 0);
await finish(page);
