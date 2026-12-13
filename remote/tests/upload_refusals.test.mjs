// environment: ALUDRA_FREE_MIN=1000000000000000
// A frame whose storage is full: the page says why a photo was not added, and does not send the
// files behind it, which would only be refused the same way.
import { statSync, writeFileSync } from "node:fs";
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { openPage, PHOTOS, SCRATCH, state } from "./lib/page.mjs";

// The storage as the state names it, changed for the page.
const storage = values => ({ after: `(path, json) => (json && json.device ? (Object.assign(json.device.storage, ${JSON.stringify(values)}), json) : undefined)` });

// The page sees room (as with a state a moment old), the frame refuses: told with its sentence.
const page = await openPage("phone", { path: "photos", fake: storage({ free_mb: 100000, upload_room_mb: null }) });
const uploads = () => page.requestsTo("/api/v2/photos?", "POST").length;
await page.chooseFiles([`${PHOTOS}/bild1.jpg`, `${PHOTOS}/bild2.jpg`, `${PHOTOS}/bild3.jpg`], "input[type=file]");
await check("the run stops at the first file with the sentence of the frame", () => page.text(".page .note.is-failed"), "Hochladen angehalten bei bild1.jpg: Der interne Speicher ist voll. 2 weitere Fotos wurden nicht gesendet.", { timeout: 20000 });
await ok("only the first file was sent", uploads() === 1, uploads());
await page.chooseFiles([`${PHOTOS}/bild2.jpg`], "input[type=file]");
await check("one file alone is named with the sentence", () => page.text(".page .note.is-failed"), "Nicht hinzugefügt: bild2.jpg: Der interne Speicher ist voll.", { timeout: 20000 });
await check("nothing was added", async () => (await state()).slideshow.photos.internal, 0);
await check("the button works again", () => page.js("document.querySelector('.primary').disabled"), false);

// A file larger than the room the state names for uploads is not sent at all: the frame would
// refuse it before reading, and the browser, still sending, would report a lost connection instead.
// The room counts, not free_mb: the frame keeps 500 MiB free and counts uploads still arriving.
const notSent = async (values, what) => {
  await page.fake(values && storage(values));
  await page.load("photos");
  const before = uploads();
  await page.chooseFiles([`${PHOTOS}/bild2.jpg`], "input[type=file]");
  await check(`${what}: the sentence that it does not fit`, () => page.text(".page .note.is-failed"), "Nicht hinzugefügt: bild2.jpg: Für diese Datei ist im Gerät nicht genug Speicher frei.", { timeout: 20000 });
  await ok(`${what}: not sent`, uploads() === before, uploads());
};
await notSent(null, "the room the frame names is too small");
await notSent({ free_mb: 100000, upload_room_mb: 0 }, "a file beyond the room for uploads, free_mb large");
await notSent({ free_mb: 0, upload_room_mb: null }, "no room named, a file beyond the free space");

// The room the page knows is a moment old and too small, the frame has more by now: the state is
// read anew before the file is refused, and the file is sent (and refused here by the full frame).
await page.fake({ after: `(path, json) => {
  if (!json || !json.device) return undefined;
  json.device.storage.upload_room_mb = window.staleRoom ? 0 : 100000;
  window.staleRoom = false;
  return json;
}` });
await page.load("photos");
await page.js("(window.staleRoom = true, window.aludra.connection.refresh({whole: true}), 1)");
await check("the page knows a room too small", () => page.js("window.aludra.state.device.storage.upload_room_mb"), 0);
const beforeStale = uploads();
await page.chooseFiles([`${PHOTOS}/bild2.jpg`], "input[type=file]");
await check("asked anew, the file is sent after all", () => page.text(".page .note.is-failed"), "Nicht hinzugefügt: bild2.jpg: Der interne Speicher ist voll.", { timeout: 20000 });
await ok("... once", uploads() === beforeStale + 1, uploads() - beforeStale);

// A large file that does not fit leaves out only itself: a smaller one behind it is still sent
// (here the frame refuses it, being full for the test).
const small = statSync(`${PHOTOS}/bild2.jpg`).size;
writeFileSync(`${SCRATCH}/gross.jpg`, Buffer.alloc(small * 3, 0xff));
await page.fake(storage({ free_mb: 100000, upload_room_mb: (small * 2) / (1024 * 1024) }));
await page.load("photos");
const sentBefore = uploads();
await page.chooseFiles([`${SCRATCH}/gross.jpg`, `${PHOTOS}/bild2.jpg`], "input[type=file]");
await check("a file beyond the room does not stop the run", () => page.text(".page .note.is-failed"), "Nicht hinzugefügt: gross.jpg: Für diese Datei ist im Gerät nicht genug Speicher frei. bild2.jpg: Der interne Speicher ist voll.", { timeout: 20000 });
await ok("... only the smaller file was sent", uploads() === sentBefore + 1, uploads() - sentBefore);
await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
