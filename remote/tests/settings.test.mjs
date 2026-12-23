// variants: phone desktop
// Sections "Diashow" and "Anzeige & Helligkeit": every setting is shown as the frame holds it,
// a change is visible at once and arrives at the service, a refused change is taken back.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { openPage, post, state, VARIANT } from "./lib/page.mjs";

// The test machine has no backlight. The frame has one.
const WITH_BACKLIGHT = "(path, json) => { if (json && json.device) { json.device.brightness_adjustable = true; return json; } }";
const page = await openPage(VARIANT, { fake: { after: WITH_BACKLIGHT } });
const slideshow = async () => (await state()).slideshow;
const device = async () => (await state()).device;
const setSlider = (value, nr = 0) =>
  page.js(`(s => { s.value = ${value}; s.dispatchEvent(new Event("input", {bubbles: true})); })(document.querySelectorAll(".slider")[${nr}])`);

// ----- Diashow -----
await post("/api/v2/settings", { interval_s: 10, shuffle: true, transition: true, fit: "contain", caption: true, fullscreen: false, fullscreen_zoom: true, fullscreen_clock: false });
await page.go("slideshow");
await check("duration as the frame holds it", async () => (await page.row("Anzeigedauer pro Foto")).value, "10 Sekunden");
await check("the slider stands on the second of ten steps", () => page.js("(s => [s.min, s.max, s.value].join())(document.querySelector('.slider'))"), "0,9,1");
await check("its ends are named", () => page.texts(".slider-end"), ends => ends.join() === "5 s,1 Std.");
const STEPS = [[0, "5 Sekunden", 5], [3, "30 Sekunden", 30], [4, "1 Minute", 60], [6, "5 Minuten", 300], [9, "1 Stunde", 3600]];
for (const [step, text, seconds] of STEPS) {
  await setSlider(step);
  await check(`step ${step} reads "${text}" at once`, async () => (await page.row("Anzeigedauer pro Foto")).value, text);
  await check(`... and the frame gets ${seconds} s`, async () => (await slideshow()).interval_s, seconds);
}
await check("the slider says its value to screen readers", () => page.js("document.querySelector('.slider').getAttribute('aria-valuetext')"), "1 Stunde");
if (VARIANT === "phone") {
  await page.drag(".slider", 0.5);
  await check("dragging the slider with the finger changes the duration", async () => (await slideshow()).interval_s, value => value !== 3600);
}
const SWITCHES = [["Zufällige Reihenfolge", "shuffle"], ["Weich überblenden", "transition"], ["Aufnahmedatum und Ort", "caption"]];
for (const [title, key] of SWITCHES) {
  await check(`${title}: on, as the frame holds it`, async () => (await page.row(title)).checked, "true");
  await page.press(title);
  await check(`${title}: off at once`, async () => (await page.row(title)).checked, "false");
  await check(`${title}: off in the frame`, async () => (await slideshow())[key], false);
}
await page.press("Bildschirm ausfüllen");
await check("Bildschirm ausfüllen switches the fit to cover", async () => (await slideshow()).fit, "cover");
await check("the notes below the groups", () => page.texts(".page .note"), notes => notes.length === 3 && notes[0].startsWith("Die Fotos nutzen den ganzen Bildschirm") && notes[1].startsWith("Schneidet Ränder ab") && notes[2].startsWith("Steht unten links"));
await check("Vollbild off: its zoom and its time are not offered", () => page.rows(), rows => rows.includes("Vollbild") && !rows.includes("Zoom-Effekt") && !rows.includes("Uhrzeit anzeigen"));
await page.press("Vollbild");
await check("Vollbild on: both appear, the zoom on, the time off", async () => [(await page.row("Zoom-Effekt")).checked, (await page.row("Uhrzeit anzeigen")).checked].join(), "true,false");
await page.press("Zoom-Effekt");
await page.press("Uhrzeit anzeigen");
await check("... and the frame holds all three", async () => (show => [show.fullscreen, show.fullscreen_zoom, show.fullscreen_clock].join())(await slideshow()), "true,false,true");
await check("Vollbild without a schedule: no times", () => page.rows(), rows => rows.includes("Nach Zeitplan") && !rows.includes("Von") && !rows.includes("Bis"));
await page.press("Nach Zeitplan");
await check("... with one: from and until", async () => [(await page.row("Von")).value, (await page.row("Bis")).value].join(), "18:00 Uhr,23:00 Uhr");
await check("... and the note tells of it", () => page.texts(".page .note"), notes => notes[0].startsWith("In dieser Zeit nutzen die Fotos"));
await check("... and the frame holds it", async () => (await slideshow()).fullscreen_schedule, show => show.enabled && show.from === "18:00" && show.until === "23:00");
const sentBefore = page.requestsTo("/api/v2/settings", "POST").length;
// Changes of one moment go out together. The moment is made long: on a busy machine three
// presses of the test take longer than the 350 ms of the page.
await page.timing({ saveDelay: 3000 });
// Two taps on one switch and one on another: a lost tap would leave a value that differs.
await page.press("Zufällige Reihenfolge", { after: 0 });
await page.press("Weich überblenden", { after: 0 });
await page.press("Zufällige Reihenfolge");
await check("three quick taps are three changes", async () => [(await slideshow()).shuffle, (await slideshow()).transition].join(), "false,true", { timeout: 15000 });
const sentTogether = page.requestsTo("/api/v2/settings", "POST").slice(sentBefore).map(request => request.body);
await ok("... sent in a single request that names both", sentTogether.length === 1 && sentTogether[0] === JSON.stringify({ shuffle: false, transition: true }), sentTogether);
await page.timing({ saveDelay: 350 });

// ----- Anzeige & Helligkeit -----
await post("/api/v2/settings", { brightness: 80, night_enabled: false, night_from: "23:00", night_until: "07:00", rotation: 0 });
await page.go("display");
await check("brightness: heading and slider from 5 to 100 in steps of 5", () => page.js("(s => [document.querySelector('.page .heading').textContent, s.min, s.max, s.step, s.value].join())(document.querySelector('.slider'))"), "Helligkeit,5,100,5,80");
await check("a small and a large sun at its ends", () => page.count("svg.slider-end"), 2);
await setSlider(35);
await check("the frame gets the brightness", async () => (await device()).brightness, 35);
await check("night rest off: no times", () => page.rows(), rows => rows.join("|") === "Nachtruhe|Bildschirm drehen");
await page.press("Nachtruhe");
await check("night rest on: from and until appear", () => page.rows(), rows => rows.join("|") === "Nachtruhe|Von|Bis|Bildschirm drehen");
await check("the times with the word Uhr", async () => [(await page.row("Von")).value, (await page.row("Bis")).value].join(), "23:00 Uhr,07:00 Uhr");
await page.step("Von", +1);
await page.step("Von", +1);
await check("two steps later run over midnight", async () => (await page.row("Von")).value, "00:00 Uhr");
await page.step("Bis", -1);
await check("a step earlier", async () => (await page.row("Bis")).value, "06:30 Uhr");
await check("the frame holds the night rest", async () => (await device()).night_rest, rest => rest.enabled && rest.from === "00:00" && rest.until === "06:30");
await check("the fields of the stepper are named for screen readers", () => page.js("[...document.querySelectorAll('.stepper button')].map(b => b.getAttribute('aria-label')).slice(0, 2).join()"), "30 Minuten früher,30 Minuten später");
await page.press("Bildschirm drehen");
await check("a tap turns the screen by 90 degrees", async () => [(await page.row("Bildschirm drehen")).value, (await device()).rotation].join(), "90°,90");
await page.press("Bildschirm drehen", { after: 0 });
await page.press("Bildschirm drehen");
await check("two quick taps turn twice", async () => (await device()).rotation, 270);
await post("/api/v2/settings", { rotation: 0 });

// Holding a field of the stepper keeps counting.
const before = (await device()).night_rest.until;
const held = await page.js("(b => { const r = b.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })([...document.querySelectorAll('.stepper button')][3])");
await page.send("Input.dispatchMouseEvent", { type: "mousePressed", x: held.x, y: held.y, button: "left", clickCount: 1, pointerType: "mouse" });
// Held until the page has stepped more than once, however long that takes on this machine.
await check("holding the field steps on and on", async () => (await page.row("Bis")).value, value => /^\d\d:\d\d Uhr$/.test(value) && !["06:30 Uhr", "07:00 Uhr"].includes(value));
await page.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: held.x, y: held.y, button: "left", clickCount: 1, pointerType: "mouse" });
const stopped = (await page.row("Bis")).value;
await check("... and the frame gets where it stopped", async () => `${(await device()).night_rest.until} Uhr`, stopped);
await ok("... which is several steps on", before === "06:30" && !["06:30 Uhr", "07:00 Uhr"].includes(stopped), stopped);

// ----- a change the frame refuses is taken back and told -----
const REFUSING = `(path, method) => (method === "POST" && path.endsWith("/api/v2/settings")
  ? {status: 400, body: {error: {code: "invalid_setting", message: "Diese Angabe passt nicht. (shuffle)"}}} : undefined)`;
await page.fake({ before: REFUSING });
await page.load("slideshow");
const shuffle = (await slideshow()).shuffle;
await page.press("Zufällige Reihenfolge");
await check("the change shows at once", async () => (await page.row("Zufällige Reihenfolge")).checked, String(!shuffle));
await check("the refusal is told with its reason", () => page.notice(), "Die Änderung wurde nicht gespeichert. Diese Angabe passt nicht.");
await check("... and the switch is back where the frame has it", async () => (await page.row("Zufällige Reihenfolge")).checked, String(shuffle));
await check("the notice goes away by itself", () => page.notice(), "", { timeout: 8000 });

// ----- the answer to a change comes after a state that was asked for later -----
// That state may have been read before the change was made (each request may take its own
// connection). Imitated: the answer to the change is held back, the next state is an old one.
const HOLDING = `(path, json) => {
  if (path.endsWith("/api/v2/settings")) return new Promise(resolve => { window.releaseChange = () => resolve(undefined); });
  if (path.endsWith("/api/v2/state") && json && window.staleState) return (old => { window.staleState = null; return old; })(window.staleState);
}`;
await page.fake({ after: HOLDING });
await page.load("slideshow");
const old = await state();
await page.js(`(window.staleState = ${JSON.stringify(old)}, 1)`);
await page.press("Zufällige Reihenfolge");
await check("the frame has the change, its answer is held back", () => page.js("typeof window.releaseChange"), "function");
await check("... an old state came meanwhile", () => page.js("window.staleState"), null);
await check("... and the switch shows the change", async () => (await page.row("Zufällige Reihenfolge")).checked, String(!old.slideshow.shuffle));
const flips = await page.js(`(async () => {
  const seen = new Set(), row = () => [...document.querySelectorAll(".row")].find(r => r.textContent.includes("Zufällige Reihenfolge"));
  window.releaseChange();
  for (let nr = 0; nr < 60; nr += 1) {
    seen.add(row().getAttribute("aria-checked"));
    await new Promise(resolve => setTimeout(resolve, 25));
  }
  return [...seen].join();
})()`);
await ok("the late answer does not turn the switch back for a moment", flips === String(!old.slideshow.shuffle), flips);

// ----- two changes of one setting reach the frame in their order -----
// The frame works on each request by itself: of two on their way the later one may be carried
// out first. Imitated: the first one is slow on its way, until a later one was answered (or,
// as nothing else is sent meanwhile, for a while).
const SLOW_FIRST = `async (path, method) => {
  if (method !== "POST" || !path.endsWith("/api/v2/settings")) return undefined;
  window.changesSent = (window.changesSent || 0) + 1;
  if (window.changesSent > 1) return undefined;
  for (let waited = 0; waited < 1500 && !window.changesAnswered; waited += 50) await new Promise(resolve => setTimeout(resolve, 50));
  return undefined;
}`;
const ANSWERED = "(path, json) => { if (path.endsWith('/api/v2/settings')) window.changesAnswered = true; }";
await post("/api/v2/settings", { rotation: 0 });
const turns = () => page.requestsTo("/api/v2/settings", "POST").filter(request => request.body.includes("rotation")).length;
const turnsBefore = turns();
await page.fake({ before: SLOW_FIRST, after: ANSWERED });
await page.load("display");
await page.press("Bildschirm drehen", { after: 0 });
await page.press("Bildschirm drehen");
await check("the row shows both turns at once", async () => (await page.row("Bildschirm drehen")).value, "180°");
await check("... and the second one stands in the frame, however slow the first was on its way", async () => [(await device()).rotation, turns() - turnsBefore].join(), "180,2");
await check("... and on the page", async () => [(await page.row("Bildschirm drehen")).value, await page.js("window.aludra.edits.pending()")].join(), "180°,false");
await post("/api/v2/settings", { rotation: 0 });

// Without a backlight the brightness is not offered.
await page.fake(null);
await page.load("display");
await check("no backlight: heading and slider are missing", async () => [await page.count(".slider"), await page.count(".page .heading")].join(), "0,0");

await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
