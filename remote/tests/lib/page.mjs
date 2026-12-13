// Drives the page for phone and computer in headless Chrome, on top of the driver of the
// project (tests/lib/cdp.mjs). Elements are found the way a user finds them: by what they say.
import { ask, connect, REMOTE, sleep, until } from "../../../tests/lib/cdp.mjs";
import { CLICKABLE, fakeScript, finders, forgiving, read, READY, steer, VIEWPORTS } from "./page_common.mjs";

export { ask, post, REMOTE, SERVICE, sleep, until, DATA, PHOTOS, SCRATCH, VARIANT } from "../../../tests/lib/cdp.mjs";

// The service under test stands still (as a frame that hangs or is out of reach), or goes on.
const SERVICE_PID = Number(process.env.ALUDRA_TEST_SERVICE_PID);
export const freezeService = frozen => process.kill(SERVICE_PID, frozen ? "SIGSTOP" : "SIGCONT");

export { VIEWPORTS };
// What the browser itself reports for an answer that is an error. The tests look at the page.
const EXPECTED_LOG = /Failed to load resource/;

// GET of the service from the test itself.
export const api = async path => (await ask(path)).json();
export const state = () => api("/api/v2/state");
export const plugin = async id => (await state()).plugins.find(entry => entry.id === id);

// Watches what the page does: its requests, the errors it logs.
function watch(page) {
  page.js = forgiving(page.js);
  page.requests = [];
  page.on("Network.requestWillBeSent", event => page.requests.push({ url: event.request.url, method: event.request.method, body: event.request.postData || "" }));
  page.on("Log.entryAdded", event => {
    if (event.entry.level === "error" && !EXPECTED_LOG.test(event.entry.text)) page.errors.push(`log: ${event.entry.text}`);
  });
  page.requestsTo = (part, method = "") => page.requests.filter(request => request.url.includes(part) && (!method || request.method === method));
  // The errors so far. A promise, as with the driver that has to ask the page for them.
  page.pageErrors = async () => page.errors;
}

// Loading, history, and the changes a test makes to the page's world: answers of fetch, the
// network.
function load(page) {
  let faked = null;
  // Takes effect with the next load, and null removes it.
  page.fake = async next => {
    if (faked) await page.send("Page.removeScriptToEvaluateOnNewDocument", { identifier: faked });
    faked = next ? (await page.send("Page.addScriptToEvaluateOnNewDocument", { source: fakeScript(next) })).identifier : null;
  };
  // Loads the page anew (an address that differs only behind the # would not load anything).
  page.load = async (to = "") => {
    await page.send("Page.navigate", { url: "about:blank" });
    await page.navigate(REMOTE + (to ? `#/${to}` : ""), { settle: 0 });
    await page.until(READY, { timeout: 10000 });
    await page.js("document.fonts.ready.then(() => 1)");
  };
  // The back and forward buttons of the browser.
  page.back = async () => { await page.js("(history.back(), 1)"); await sleep(150); };
  page.forward = async () => { await page.js("(history.forward(), 1)"); await sleep(150); };
  // The frame is out of reach for the page (as if it were switched off), or back.
  page.offline = offline => page.send("Network.emulateNetworkConditions", { offline, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
}

// Presses a point of the window: finger on the phone, mouse on the computer.
function pressing(page, kind) {
  const point = finder => page.js(`(() => { const e = ${finder}; if (!e) return null;
    const seen = (b => b.top >= 0 && b.bottom <= innerHeight)(e.getBoundingClientRect());
    if (!seen) e.scrollIntoView({block: "center"});
    const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2, top = document.elementFromPoint(x, y);
    return {x, y, hits: Boolean(top) && (e.contains(top) || top.contains(e))}; })()`);
  page.pressPoint = (x, y, after = 120) => (kind === "desktop" ? page.clickXY(x, y, after) : page.tapXY(x, y, after));
  return async (finder, what, after) => {
    const found = await until(() => point(finder), { timeout: 5000 });
    if (!found) throw new Error(`not found or not visible: ${what}`);
    if (!found.hits) page.errors.push(`covered: ${what}`);
    await page.pressPoint(found.x, found.y, after);
  };
}

// Presses, types and keys as a user does.
function act(page, kind) {
  const pressAt = pressing(page, kind);
  // Presses what says `text` (finger on the phone, mouse on the computer).
  page.press = (text, { within = CLICKABLE, after = 120 } = {}) => pressAt(finders.saying(text, within), text, after);
  page.pressSelector = (selector, { nr = 0, after = 120 } = {}) => pressAt(finders.nth(selector, nr), selector, after);
  // The field of a stepper in the row with this name: direction -1 (first field) or +1.
  page.step = (title, direction, options) => pressAt(finders.stepper(title, direction), `stepper of ${title}`, (options && options.after) || 120);
  // Types into the field that says `label` (its label, name for screen readers or placeholder).
  page.type = async (label, text) => {
    const finder = finders.field(label);
    const found = await until(() => page.js(`(e => { if (!e) return false; e.focus(); e.select && e.select(); return true; })(${finder})`), { timeout: 5000 });
    if (!found) throw new Error(`no field: ${label}`);
    await page.send("Input.insertText", { text });
    if (text === "") await page.js(`(e => { e.value = ""; e.dispatchEvent(new Event("input", {bubbles: true})); })(document.activeElement)`);
    await sleep(60);
  };
  page.key = async (key, { shift = false } = {}) => {
    const codes = { Enter: 13, Escape: 27, Tab: 9, " ": 32, ArrowLeft: 37, ArrowUp: 38, ArrowRight: 39, ArrowDown: 40 };
    const event = { key, code: key === " " ? "Space" : key, windowsVirtualKeyCode: codes[key], modifiers: shift ? 8 : 0, text: key === "Enter" ? "\r" : key === " " ? " " : undefined };
    await page.send("Input.dispatchKeyEvent", { type: "keyDown", ...event });
    await page.send("Input.dispatchKeyEvent", { type: "keyUp", ...event });
    await sleep(80);
  };
}

// Opens a tab with the page. `kind`: phone, small or desktop. `fake`: see fakeScript.
export async function openPage(kind = "phone", { path = "", fake = null } = {}) {
  const page = await connect({ url: null });
  const [width, height, mobile] = VIEWPORTS[kind];
  page.kind = kind;
  watch(page);
  load(page);
  steer(page);
  read(page);
  act(page, kind);
  await page.send("Network.enable");
  await page.send("Log.enable");
  await page.viewport(width, height, mobile);
  await page.touch(kind !== "desktop");
  await page.fake(fake);
  await page.load(path);
  return page;
}

// Requests of a page that went anywhere but to the frame.
export const foreignRequests = page => page.requests.map(request => request.url).filter(url => !url.startsWith(REMOTE) && !url.startsWith("data:") && !url.startsWith("blob:"));
