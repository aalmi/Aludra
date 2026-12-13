// photos: 3
// An action the frame refuses or cannot do is told as a sentence, the question box closes and
// the action can be tried again. The answers of the frame are
// replaced in the page: `window.failing` holds the status every POST gets, 0 for none.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { api, openPage, post } from "./lib/page.mjs";

const BEFORE = `(path, method) => {
  const status = window.failing || 0;
  if (!status || method !== "POST") return undefined;
  const said = window.failingWith;
  return {status, body: said ? {error: {code: "busy", message: said}} : {}};
}`;
// What the page says by itself when the frame sends a status without a sentence.
const GENERAL = {
  403: "Aludra hat die Anfrage abgelehnt.",
  413: "Das ist zu groß für das Gerät.",
  507: "Der interne Speicher ist voll.",
  500: "Im Gerät ist ein Fehler aufgetreten. Bitte noch einmal versuchen.",
  400: "Das hat nicht geklappt.",
};
const NOT_SAVED = "Die Änderung wurde nicht gespeichert. ";

const page = await openPage("phone", { path: "photos/manage", fake: { before: BEFORE } });
const failing = (status, said = "") => page.js(`(window.failing = ${status}, window.failingWith = ${JSON.stringify(said)}, 1)`);
const internal = async () => (await api("/api/v2/photos")).photos.filter(entry => entry.source === "internal").length;
const boxes = () => page.count(".dialog");

// ----- an action behind a question: deleting -----
await check("three photos in the device", internal, 3);
for (const [status, sentence] of Object.entries(GENERAL)) {
  await failing(Number(status));
  await page.press("Alle Fotos im Gerät löschen");
  await page.press("Alle löschen");
  await check(`status ${status} without a sentence: the page finds one`, () => page.notice(), sentence);
  await check(`... the question is gone and nothing is deleted (${status})`, async () => [await boxes(), await internal()].join(), "0,3");
}
await failing(503, "A note for people reading the API");
await page.press("Alle Fotos im Gerät löschen");
await page.press("Alle löschen");
await check("a refusal is said by its code, never by the note beside it", () => page.notice(), "Aludra ist gerade beschäftigt. Bitte gleich noch einmal versuchen.");
await page.offline(true);
await failing(0);
await page.press("Alle Fotos im Gerät löschen");
await page.press("Alle löschen");
await check("the frame out of reach: said so, the question closes", async () => [await page.notice(), await boxes()].join("|"), "Aludra ist gerade nicht erreichbar.|0", { timeout: 15000 });
await page.offline(false);
await check("nothing was deleted on the way", internal, 3);
await page.load("photos/manage");
await page.press("Alle Fotos im Gerät löschen");
await page.press("Alle löschen");
await check("the action works again once the frame does", internal, 0);

// ----- actions of the section Allgemein -----
await page.load("general");
await failing(500);
await page.press("Neu starten");
await page.press("Neu starten", { within: ".dialog button" });
await check("a restart the frame cannot do: told, no box that waits for the frame", async () => [await page.notice(), await boxes()].join("|"), `${GENERAL[500]}|0`);
await page.press("Ausschalten");
await page.press("Ausschalten", { within: ".dialog button" });
await check("the same for switching off", async () => [await page.notice(), await boxes()].join("|"), `${GENERAL[500]}|0`);
await failing(403);
await page.press("Diagnosebericht schreiben");
await check("a report that is refused: told, the row works again", async () => [await page.notice(), (await page.row("Diagnosebericht schreiben")).off].join("|"), `${GENERAL[403]}|false`);

// ----- a setting that cannot be stored -----
await failing(0);
await page.load("slideshow");
const shuffle = async () => (await page.row("Zufällige Reihenfolge")).checked;
const was = await shuffle();
await failing(507);
await page.press("Zufällige Reihenfolge");
await check("a change the frame refuses: said why, and the switch goes back", async () => [await page.notice(), await shuffle()].join("|"), `${NOT_SAVED}${GENERAL[507]}|${was}`, { timeout: 8000 });
await failing(0);
await page.press("Zufällige Reihenfolge");
await check("the next change is stored", async () => String((await api("/api/v2/state")).slideshow.shuffle), String(was !== "true"));
await post("/api/v2/settings", { shuffle: was === "true" });

await ok("no errors in the page", page.errors.length === 0, page.errors.join(" | "));
await finish(page);
