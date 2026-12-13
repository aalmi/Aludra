// The question whether positions of photos may go to the map service
// (`slideshow.place_names.ask` of the state): asked once while the frame says so, either answer becomes the
// setting, and after an answer the frame asks no more.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { openPage, post, state } from "./lib/page.mjs";

// The photos of the test have no position: the frame is told to ask until the page answered.
const ASKING = `(path, json) => {
  if (!path.endsWith("/api/v2/state") || !json || !json.slideshow || window.placeNamesAnswered) return undefined;
  json.slideshow.place_names.ask = true;
  return json;
}`;
const BEFORE = `(path, method) => { if (method === "POST" && path.endsWith("/api/v2/settings")) window.placeNamesAnswered = true; }`;
const dialogTitle = page => page.text(".dialog-title");
const sentSettings = page => page.requestsTo("/api/v2/settings", "POST").map(request => request.body);

const page = await openPage("phone", { fake: { before: BEFORE, after: ASKING } });
await check("the frame asks: the question stands", () => dialogTitle(page), "Ortsnamen anzeigen?");
await check("... it says what leaves the device", () => page.text(".dialog-text"), text => (text || "").includes("auf etwa einen Kilometer gerundete Position"));
await check("... with the two answers", () => page.texts(".dialog-buttons button"), buttons => buttons.join("|") === "Nicht erlauben|Erlauben");
await page.press("Erlauben", { within: "button" });
await check("Erlauben switches the lookup on", () => sentSettings(page), bodies => bodies.includes('{"place_names":true}'));
await check("the frame keeps the decision", async () => (await state()).slideshow.place_names.enabled, true);
await check("the question is gone and does not come back", () => page.count(".dialog"), 0);

const other = await openPage("phone", { fake: { before: BEFORE, after: ASKING } });
await check("asked again in another page", () => dialogTitle(other), "Ortsnamen anzeigen?");
await other.press("Nicht erlauben", { within: "button" });
await check("Nicht erlauben switches it off", async () => (await state()).slideshow.place_names.enabled, false);
await check("... and decides as well: the frame does not ask", async () => (await state()).slideshow.place_names.ask, false);

// Something else changes on the frame: a new state reaches the pages.
const somethingChanges = async () => post("/api/v2/settings", { shuffle: !(await state()).slideshow.shuffle });

// Decided on the frame's own screen while the question stands here: it closes, nothing is sent.
const FRAME_ASKS = ASKING.replace("window.placeNamesAnswered", "window.frameDecided");
const third = await openPage("phone", { fake: { after: FRAME_ASKS } });
await check("the question stands on a third page", () => dialogTitle(third), "Ortsnamen anzeigen?");
await third.js("(window.frameDecided = true, 1)");
await somethingChanges();
await check("decided on the frame: the question here closes", () => third.count(".dialog"), 0, { timeout: 8000 });
await ok("... and this page sends no answer over the decision", sentSettings(third).length === 0, sentSettings(third));

// An answer that does not get through: the question comes again with the next state.
const REFUSING = `(path, method) => {
  if (method !== "POST" || !path.endsWith("/api/v2/settings")) return undefined;
  if (!window.letThrough) return {status: 503, body: {error: {code: "busy", message: "Gerade beschäftigt."}}};
  window.placeNamesAnswered = true;
  return undefined;
}`;
const fourth = await openPage("phone", { fake: { before: REFUSING, after: ASKING } });
await check("asked on a fourth page", () => dialogTitle(fourth), "Ortsnamen anzeigen?");
await fourth.press("Erlauben", { within: "button" });
await check("the answer did not get through: told", () => fourth.notice(), "Aludra ist gerade beschäftigt. Bitte gleich noch einmal versuchen.");
await check("... the question is gone for the moment", () => fourth.count(".dialog"), 0);
await fourth.js("(window.letThrough = true, 1)");
await somethingChanges();
await check("with the next state it is asked again", () => dialogTitle(fourth), "Ortsnamen anzeigen?", { timeout: 8000 });
await fourth.press("Erlauben", { within: "button" });
await check("... and the answer is kept", async () => (await state()).slideshow.place_names.enabled, true);

// The frame forgets this browser while the question stands: the question goes with the
// settings, the pairing takes its place and gets the keyboard.
const fifth = await openPage("phone", { fake: { after: FRAME_ASKS } });
await check("asked on a fifth page", () => dialogTitle(fifth), "Ortsnamen anzeigen?");
await fifth.unpair();
await fifth.js("(document.dispatchEvent(new Event('visibilitychange')), 1)");
await check("forgotten by the frame, the page asks for a code", () => fifth.text(".pairing .large-title"), "Mit Aludra koppeln", { timeout: 8000 });
await check("... the question is gone", () => fifth.count(".dialog"), 0);
await check("... and holds no focus", () => fifth.js("Boolean(document.activeElement && document.activeElement.closest('.dialog'))"), false);
await post("/api/v2/pairing/cancel", {});
await finish(page, other, third, fourth, fifth);
