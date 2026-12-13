// variants: phone desktop
// environment: ALUDRA_UPLOAD_MAX=1048576
// Adding photos: several files with progress and a way to
// stop, and what happens to files the frame
// cannot take. The frame of this test takes files up to 1 MB.
import { execFileSync } from "node:child_process";
import { existsSync, writeFileSync } from "node:fs";
import { check, finish, ok, steady } from "../../tests/lib/checks.mjs";
import { api, freezeService, openPage, PHOTOS, post, SCRATCH, sleep, state, VARIANT } from "./lib/page.mjs";

const photo = number => `${PHOTOS}/bild${number}.jpg`;
const page = await openPage(VARIANT, { path: "photos" });
const internal = async () => (await api("/api/v2/photos")).photos.filter(entry => entry.source === "internal");
const choose = files => page.chooseFiles(files, "input[type=file]");
const result = () => page.text(".page .note[role]");
const uploads = () => page.requestsTo("/api/v2/photos?", "POST").length;
// Slow enough to watch an upload of 200 kB for some seconds, or as fast as the machine.
const speed = bytesPerSecond => page.send("Network.emulateNetworkConditions", { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: bytesPerSecond });

await check("the page starts with what the slideshow holds", () => page.js("[...document.querySelectorAll('.page .row')].filter(r => r.querySelector('.row-value')).map(r => r.querySelector('.row-name').textContent + ': ' + r.querySelector('.row-value').textContent).join(' | ')"),
  text => text.startsWith("Insgesamt: 4 Fotos | Im Gerät: 0 Fotos | Auf der SD-Karte: 4 Fotos | Freier Speicher im Gerät: ") && /\d (GB|MB)$/.test(text));
await check("no field for a caption: only chosen photos get one, on the page of the photos in the device", () => page.count(".page input:not([type=file])"), 0);

// The button opens the file chooser of the device, for several pictures.
await page.send("Page.setInterceptFileChooserDialog", { enabled: true });
const chooser = new Promise(resolve => page.on("Page.fileChooserOpened", resolve));
await page.press("Fotos hinzufügen");
await check("the main button opens the file chooser for several files", async () => (await chooser).mode, "selectMultiple");
await page.send("Page.setInterceptFileChooserDialog", { enabled: false });
await check("pictures of every kind may be chosen, HEIC of an iPhone too", () => page.js("document.querySelector('input[type=file]').accept"), "image/*,.heic,.heif");

// One photo, slowly: the progress can be watched.
await speed(120 * 1024);
await choose([photo(1)]);
await check("while a photo is sent the button is pale", () => page.js("document.querySelector('.primary').disabled && document.querySelector('.primary').classList.contains('is-off')"), true);
await check("... a row tells what happens", () => page.text(".page .row span"), "Foto wird hochgeladen …");
await check("... with a bar that fills", () => page.js("Number((document.querySelector('[role=progressbar]') || {getAttribute: () => 0}).getAttribute('aria-valuenow'))"), now => now > 5 && now < 100);
const leaving = "(e => { window.dispatchEvent(e); return e.defaultPrevented; })(new Event('beforeunload', {cancelable: true}))";
await ok("... and the browser asks before the page is left", await page.js(leaving));
await choose([photo(2)]);
await check("the photo is added and counted", async () => [await result(), (await page.row("Im Gerät")).value, (await page.row("Insgesamt")).value].join("|"), "1 Foto hinzugefügt.|1 Foto|5 Fotos", { timeout: 20000 });
await ok("files chosen while an upload runs start no second one", uploads() === 1, uploads());
await check("afterwards the button works again and the row is gone", async () => [await page.js("document.querySelector('.primary').disabled"), await page.count("[role=progressbar]")].join(), "false,0");
await ok("... and the page may be left without a question", !(await page.js(leaving)));

// Several photos, and stopping in the middle.
await choose([photo(2), photo(3), photo(4)]);
await check("several files: the row counts them", () => page.text(".page .row span"), "Foto 2 von 3 …", { timeout: 20000 });
await page.press("Hochladen abbrechen");
await check("Abbrechen stops the run and says what was added", result, "Hochladen abgebrochen. 1 Foto hinzugefügt.");
const stored = (await steady(internal)).length;
await ok("... the file on its way and the ones behind it are not stored", stored === 2, stored);
await speed(-1);
await choose([photo(2), photo(3), photo(4)]);
await check("three photos are added", async () => [await result(), (await state()).slideshow.photos.internal].join("|"), "3 Fotos hinzugefügt.|5", { timeout: 20000 });

// What the frame cannot take.
writeFileSync(`${SCRATCH}/notiz.jpg`, "Das ist kein Bild.");
writeFileSync(`${SCRATCH}/leer.jpg`, "");
writeFileSync(`${SCRATCH}/riesig.jpg`, Buffer.alloc(1024 * 1024 + 10, 0xff));
const before = uploads();
await choose([`${SCRATCH}/notiz.jpg`, photo(1), `${SCRATCH}/riesig.jpg`, `${SCRATCH}/leer.jpg`]);
await check("every refused file is named with the reason, in the warning colour; the good one is added", async () => [await result(), await page.count(".page .note.is-failed[role]")].join("|"),
  "1 Foto hinzugefügt. Nicht hinzugefügt: notiz.jpg: Diese Datei ließ sich nicht als Bild lesen. riesig.jpg: Die Datei ist zu groß (höchstens 1 MB). leer.jpg: Die Datei ist leer.|1", { timeout: 20000 });
await ok("a file that is too large is not sent at all", uploads() === before + 3, uploads() - before);

if (existsSync("/usr/bin/sips")) {
  execFileSync("/usr/bin/sips", ["-s", "format", "heic", photo(1), "--out", `${SCRATCH}/IMG_0001.HEIC`], { stdio: "ignore" });
  await choose([`${SCRATCH}/IMG_0001.HEIC`]);
  await check("a HEIC file of an iPhone is added", result, "1 Foto hinzugefügt.", { timeout: 30000 });
} else {
  console.log("note: no sips on this machine, the HEIC upload through the page is not checked here");
}

// The frame is out of reach, or goes silent in the middle of an upload.
await page.offline(true);
await choose([photo(3)]);
await check("out of reach: told for the file", result, "Nicht hinzugefügt: bild3.jpg: Die Verbindung zum Gerät ist abgebrochen.", { timeout: 20000 });
// Several files: the files behind the first would only fail the same way, one after the other.
const tried = uploads();
await choose([photo(3), photo(4), photo(1)]);
await check("out of reach with several files: the run stops at the first and says how many were not sent", result,
  "Hochladen angehalten bei bild3.jpg: Die Verbindung zum Gerät ist abgebrochen. 2 weitere Fotos wurden nicht gesendet.", { timeout: 20000 });
await ok("... the others were not tried", uploads() === tried + 1, uploads() - tried);
await check("... in the warning colour, and the button works again", () => page.js("document.querySelector('.page .note.is-failed[role]') !== null && !document.querySelector('.primary').disabled"), true);
await page.offline(false);
await page.timing({ uploadStall: 1500, uploadAnswer: 2500 });
await speed(40 * 1024);
await choose([photo(3)]);
await check("an upload is under way", () => page.count("[role=progressbar]"), 1);
await sleep(700);
freezeService(true);
await check("a frame that goes silent is given up after a while", result, "Nicht hinzugefügt: bild3.jpg: Die Verbindung zum Gerät ist abgebrochen.", { timeout: 20000 });
freezeService(false);
await speed(-1);
// The frame had the whole file before it stood still: it may store it once it goes on.
await steady(internal, { quiet: 2500 });

// ----- no caption with an upload -----
await ok("an upload names the file and nothing else", page.requestsTo("/api/v2/photos?", "POST").every(request => /\/api\/v2\/photos\?name=[^&]*$/.test(request.url)));
await page.js("(localStorage.setItem('aludra-caption-place', 'Kiel'), localStorage.setItem('aludra-caption-date', '2024-05-06'), 1)");
await page.load("photos");
await check("place and date an earlier page kept in the browser are gone", () => page.js("[localStorage.getItem('aludra-caption-place'), localStorage.getItem('aludra-caption-date'), Object.keys(localStorage).filter(key => key !== 'aludra-language').length].join()"), ",,0");
await check("the photos added carry no caption", async () => (await internal()).some(entry => entry.place || entry.day), false);

await post("/api/v2/photos/delete", { all: true });
await check("photos deleted elsewhere: the counts follow", async () => (await page.row("Im Gerät")).value, "0 Fotos");
// The frame forgets this browser while photos are on their way: the run stops at the next file and
// the page asks for a code, instead of trying every file behind it.
await speed(60 * 1024);
const sentBefore = uploads();
await choose([photo(1), photo(2), photo(3)]);
await check("an upload of three is under way", () => page.text(".page .row span"), "Foto 1 von 3 …");
await page.unpair();
await check("forgotten meanwhile: the page asks for a code", () => page.text(".pairing .large-title"), "Mit Aludra koppeln", { timeout: 20000 });
await speed(-1);
// The question about the state may tell first while a file is still on its way: the run ends with
// that file's answer. Loaded before that, the page would ask whether to leave.
await page.until("!window.aludra.uploads.running", { timeout: 20000 });
await ok("... and the third file was not tried", uploads() - sentBefore <= 2, uploads() - sentBefore);
await post("/api/v2/pairing/cancel", {});
await page.pair();
await page.load("photos");
await check("paired again, the button works", () => page.js("document.querySelector('.primary').disabled"), false);
await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
