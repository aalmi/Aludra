// variants: phone desktop
// photos: 6
// "Fotos im Gerät": the grid, selecting, captioning and
// deleting with a question first. The frame of this test starts with six photos in the device.
import { readFileSync } from "node:fs";
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { api, ask, openPage, PHOTOS, post, state, VARIANT } from "./lib/page.mjs";

const page = await openPage(VARIANT, { path: "photos" });
const internal = async () => (await api("/api/v2/photos")).photos.filter(entry => entry.source === "internal");
const tiles = () => page.count(".photo");
const pressed = () => page.js("[...document.querySelectorAll('.photo')].map(b => b.getAttribute('aria-pressed') === 'true' ? 1 : 0).join('')");
const tile = nr => page.pressSelector(".photo", { nr });
const dialog = async () => [await page.text(".dialog-title"), await page.text(".dialog-text"), (await page.texts(".dialog button")).join("/")].join("|");
const deletions = () => page.requestsTo("/api/v2/photos/delete", "POST").length;
const inputs = () => page.js("[...document.querySelectorAll('.page input')].map(i => i.value + ':' + i.placeholder).join()");

// A JPEG with its capture time as EXIF data, as remote/tools/shots.py writes it.
function withCaptureTime(jpeg, taken) {
  const text = Buffer.from(`${taken}\0`, "ascii");
  const tiff = Buffer.alloc(44);
  tiff.write("II", 0, "ascii");
  tiff.writeUInt16LE(42, 2);
  tiff.writeUInt32LE(8, 4);
  for (const [at, tag, type, count, value] of [[8, 0x8769, 4, 1, 26], [26, 0x9003, 2, text.length, 44]]) {
    tiff.writeUInt16LE(1, at);
    tiff.writeUInt16LE(tag, at + 2);
    tiff.writeUInt16LE(type, at + 4);
    tiff.writeUInt32LE(count, at + 6);
    tiff.writeUInt32LE(value, at + 10);
  }
  const content = Buffer.concat([Buffer.from("Exif\0\0", "binary"), tiff, text]);
  const length = Buffer.alloc(2);
  length.writeUInt16BE(content.length + 2);
  return Buffer.concat([jpeg.subarray(0, 2), Buffer.from([0xff, 0xe1]), length, content, jpeg.subarray(2)]);
}

await check("Im Gerät names the number and leads on", async () => (row => `${row.value}|${row.href}`)(await page.row("Im Gerät")), "6 Fotos|#/photos/manage");
await page.press("Im Gerät");
await check("the page of the photos in the device", async () => [await page.title(), await page.text(".page .note")].join("|"), "Fotos im Gerät|Fotos antippen, um sie auszuwählen.");
await check("six tiles, each a button with a name, none selected", async () => [await tiles(), await pressed(), await page.js("[...document.querySelectorAll('.photo')].map(b => b.getAttribute('aria-label')).slice(0, 2).join()")].join("|"), "6|000000|Foto 1,Foto 2");
await check("every visible thumbnail is loaded in thumbnail size", () => page.js("[...document.querySelectorAll('.photo img')].every(i => i.complete && i.naturalWidth > 0 && i.naturalWidth <= 320 && i.src.includes('size=thumb') && i.alt === '')"), true);
await check("the tiles are squares at least 98 wide, 3 apart", () => page.js("(t => { const a = t[0].getBoundingClientRect(), b = t[1].getBoundingClientRect(); return [Math.abs(a.width - a.height) < 0.6, a.width >= 98, Math.round(b.left - a.right)].join(); })(document.querySelectorAll('.photo'))"), "true,true,3");
await check(VARIANT === "phone" ? "phone: three tiles in a row" : "computer: six tiles in a row", () => page.js("(t => [...t].filter(x => x.getBoundingClientRect().top === t[0].getBoundingClientRect().top).length)(document.querySelectorAll('.photo'))"), VARIANT === "phone" ? 3 : 6);
await check("below the grid: deleting all, and what stays", async () => [(await page.rows()).join(), (await page.texts(".page .note")).pop()].join("|"), "Alle Fotos im Gerät löschen|Fotos auf der SD-Karte bleiben erhalten.");

// Selecting.
await tile(1);
await tile(2);
await check("two tiles tapped: selected, shown paler with a filled mark", async () => [await pressed(), await page.js("getComputedStyle(document.querySelectorAll('.photo img')[1]).opacity")].join("|"), "011000|0.55");
await check("the bar says how many and offers what can be done", () => page.js("(b => [b.querySelector('p').textContent, ...[...b.querySelectorAll('.text-button')].map(e => e.textContent)].join('|'))(document.querySelector('.selection-bar'))"), "2 Fotos ausgewählt|Aufheben|Beschriften|Löschen");
await check("the bar does not push anything sideways", () => page.sideways(), list => list.length === 0);
await tile(1);
await check("a second tap takes a photo out again", async () => [await pressed(), await page.text(".selection-bar p")].join("|"), "001000|1 Foto ausgewählt");
await page.press("Aufheben");
await check("Aufheben clears the selection, the hint is back", async () => [await pressed(), await page.count(".selection-bar"), await page.text(".page .note")].join("|"), "000000|0|Fotos antippen, um sie auszuwählen.");

// Captioning the selection.
await tile(0);
await page.press("Beschriften");
await check("a page for the caption of the selection", async () => [await page.title(), await page.path(), await page.js("[...document.querySelectorAll('.page input')].map(i => i.type + ':' + i.value).join()")].join("|"), "1 Foto beschriften|photos/manage/caption|text:,date:");
// An empty field for the day says what to do, in the grey of the other placeholder (Safari on the
// iPhone shows nothing in such a field).
const dayHint = () => page.js("(hint => hint && [hint.textContent, getComputedStyle(hint).color === getComputedStyle(document.querySelector('.page input'), '::placeholder').color, getComputedStyle(document.querySelector('.page input[type=date]')).color].join('|'))(document.querySelector('.page .field-placeholder'))");
await check("the empty field for the day says „Datum wählen“ instead of the pattern of the browser", dayHint, "Datum wählen|true|rgba(0, 0, 0, 0)");
await page.type("Ort", "Rügen");
await page.js("(i => { i.value = '2024-05-06'; i.dispatchEvent(new Event('input', {bubbles: true})); })(document.querySelector('.page input[type=date]'))");
await check("with a day chosen the sentence is gone and the day shows", async () => [await dayHint(), await page.js("getComputedStyle(document.querySelector('.page input[type=date]')).color !== 'rgba(0, 0, 0, 0)'")].join("|"), "|true");
await page.pressTwice("Übernehmen");
await check("stored, told, back at the grid, nothing selected", async () => [await page.notice(), await page.title(), await pressed()].join("|"), "Beschriftung übernommen für 1 Foto.|Fotos im Gerät|000000");
await check("the frame holds place and date", async () => (first => `${first.place}|${new Date(first.taken * 1000).toISOString().slice(0, 10)}`)((await internal())[0]), "Rügen|2024-05-06");
await ok("a second tap on Übernehmen sent nothing twice", page.requestsTo("/api/v2/photos/caption", "POST").length === 1);
await check("the tile names place and date for screen readers", () => page.js("document.querySelector('.photo').getAttribute('aria-label')"), "Foto 1, Rügen, 06.05.2024");
await tile(0);
await page.press("Beschriften");
await check("the fields start with what the selected photos share", () => page.js("[...document.querySelectorAll('.page input')].map(i => i.value).join()"), "Rügen,2024-05-06");
await page.key("Escape");
await check("Escape leads back to the grid, the selection stays", async () => [await page.title(), await pressed()].join("|"), "Fotos im Gerät|100000");

// Deleting, with a question first.
await page.press("Löschen");
await check("one photo: the question", dialog, "Dieses Foto löschen?|Es wird vom Gerät entfernt.|Abbrechen/Löschen");
await check("the question is a dialog for screen readers, the keyboard starts on Abbrechen, the confirmation is red", () => page.js("(d => [d.getAttribute('role'), d.getAttribute('aria-modal'), document.getElementById(d.getAttribute('aria-labelledby')).textContent, document.activeElement.textContent, d.querySelectorAll('button')[1].classList.contains('is-destructive'), document.querySelector('.detail').getAttribute('aria-hidden')].join('|'))(document.querySelector('.dialog'))"), "alertdialog|true|Dieses Foto löschen?|Abbrechen|true|true");
await page.key("Tab");
await page.key("Tab");
await check("the keyboard stays inside the question", () => page.js("document.querySelector('.dialog').contains(document.activeElement)"), true);
await page.key("Escape");
await check("Escape stands for Abbrechen: nothing is deleted, the question is gone", async () => [await page.count(".dialog"), await tiles(), (await internal()).length].join(), "0,6,6");
await page.press("Löschen");
await page.pressSelector(".dialog-title");
await check("a tap on the box itself does nothing", () => page.count(".dialog"), 1);
await page.pressPoint(8, 8);
await check("a tap next to the box closes it like Abbrechen", async () => [await page.count(".dialog"), (await internal()).length].join(), "0,6");
await page.press("Löschen");
await page.press("Löschen", { within: ".dialog button" });
await check("confirmed: the photo is gone from the grid and the frame", async () => [await tiles(), (await internal()).length, await pressed()].join("|"), "5|5|00000");
await tile(0);
await tile(2);
await tile(4);
await page.press("Löschen");
await check("several photos: the question names the number", dialog, "3 Fotos löschen?|Sie werden vom Gerät entfernt.|Abbrechen/Löschen");
const sent = deletions();
await page.pressTwice("Löschen", ".dialog button");
await check("three photos deleted", async () => [await tiles(), (await internal()).length].join(), "2,2");
await ok("a second tap deleted nothing more", deletions() === sent + 1 && (await internal()).length === 2, deletions() - sent);

// Deleting all.
await page.press("Alle Fotos im Gerät löschen");
await check("all: the question", dialog, "Alle Fotos im Gerät löschen?|Fotos auf der SD-Karte bleiben erhalten.|Abbrechen/Alle löschen");
await page.press("Alle löschen");
await check("the device is empty and the page says so", async () => [await tiles(), await page.text(".status-title"), await page.text(".status p:last-child")].join("|"), "0|Keine Fotos im Gerät|Unter „Fotos“ lassen sich welche hinzufügen. Fotos auf der SD-Karte erscheinen hier nicht.");
await check("the photos of the card are still there", async () => (photos => `${photos.count},${photos.internal}`)((await state()).slideshow.photos), "4,0");

// A photo added from elsewhere appears without a reload.
const upload = await ask(`/api/v2/photos?name=neu.jpg`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: readFileSync(`${PHOTOS}/bild1.jpg`) });
await ok("upload from another device", upload.status === 200, upload.status);
await post("/api/v2/photos/caption", { ids: [(await upload.json()).id], place: "Kiel", date: null });
await check("it appears in the grid", async () => [await tiles(), await page.js("(b => b && b.getAttribute('aria-label'))(document.querySelector('.photo'))")].join("|"), text => text.startsWith("1|Foto 1, Kiel"));
await check("with a single photo there is no row for deleting all", () => page.rows(), rows => rows.length === 0);

// The day of a photo is the one it was taken on: a summer night seen in the winter is not put on
// the day before (the offset of today is not the one of that night).
const night = await ask(`/api/v2/photos?name=sommer.jpg`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: withCaptureTime(readFileSync(`${PHOTOS}/bild2.jpg`), "2024:07:01 00:30:00") });
await ok("a photo of a summer night is added", night.status === 200, night.status);
await check("its tile names the day it was taken on", () => page.js("(b => b && b.getAttribute('aria-label'))(document.querySelectorAll('.photo')[1])"), "Foto 2, 01.07.2024");
await tile(1);
await page.press("Beschriften");
await check("... and so does the caption", inputs, ":Zum Beispiel Kiel,2024-07-01:");
await page.key("Escape");

// Two photos with different captions: a field where they differ starts empty and, left empty,
// leaves each photo what it has.
await tile(0);
await check("both are selected", pressed, "11");
await page.press("Beschriften");
await check("where they differ the fields start empty and say so", async () => [await inputs(), (await page.texts(".page .note")).pop()].join("|"),
  ":Verschiedene Orte,:|Ort und Datum stehen unten links im Foto. Wo die Fotos Verschiedenes haben, behält jedes seine Angabe, solange das Feld leer bleibt.");
await page.type("Ort", "Sylt");
await page.press("Übernehmen");
await check("only the place is changed: each photo keeps its own day", async () => (await internal()).map(photo => `${photo.place} ${photo.day}`).join(), "Sylt null,Sylt 2024-07-01");
await check("... the date was not even sent", () => JSON.parse(page.requestsTo("/api/v2/photos/caption", "POST").pop().body).date, null);
await tile(0);
await tile(1);
await page.press("Beschriften");
await page.press("Übernehmen");
await check("nothing changed: nothing is sent, back at the grid", async () => [page.requestsTo("/api/v2/photos/caption", "POST").length, await page.title()].join("|"), "2|Fotos im Gerät");

await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
