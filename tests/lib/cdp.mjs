// Drives a page in headless Chrome over the DevTools protocol (Node 22+: fetch and WebSocket built in).
// The addresses of service and browser come from the job that starts them (remote/tests/job.py).
import { readFileSync } from "node:fs";

const need = name => { const value = process.env[name]; if (!value) throw new Error(`${name} is not set - start this file through ./check remote`); return value; };
export const PORT = need("ALUDRA_TEST_PORT");
export const SERVICE = `http://127.0.0.1:${PORT}`;
export const REMOTE = `http://${need("ALUDRA_TEST_REMOTE_NAME")}:${PORT}/`;          // the frame's own name
export const DATA = need("ALUDRA_TEST_DATA");          // data directory of the service under test
export const PHOTOS = need("ALUDRA_TEST_PHOTOS");      // generated photos bild1.jpg ... bild4.jpg
export const SCRATCH = need("ALUDRA_TEST_SCRATCH");    // for files a test creates itself
export const VARIANT = process.env.ALUDRA_TEST_VARIANT || "";
// Asked for when a tab is opened: a test driven through WebDriver (Safari) has no such port.
const cdp = () => `http://127.0.0.1:${need("ALUDRA_TEST_CDP_PORT")}`;
// The test itself speaks to the service as the display does. The browser it drives is paired.
// A test of pairing takes the cookie away (`unpair`).
export const DISPLAY = { Authorization: `Bearer ${need("ALUDRA_TEST_DISPLAY_TOKEN")}` };
export const DEVICE_COOKIE = need("ALUDRA_TEST_DEVICE_COOKIE");
const COOKIE_HOSTS = [need("ALUDRA_TEST_REMOTE_NAME"), need("ALUDRA_TEST_REMOTE_ADDRESS"), "127.0.0.1"];
const NEWS_IMAGE = readFileSync(PHOTOS + "/bild1.jpg").toString("base64");

// Requests of any page for addresses outside the test machine (they are refused).
export const externalRequests = [];

export const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

// What a look at the page gives when it fails there (an element is not there yet): no answer at
// all. `until` waits on and a check never takes it, so "the text changed" cannot pass on the
// message of an error.
export class PageError {
  constructor(message) {
    this.message = message;
  }
  toJSON() {
    return `in page: ${this.message}`;
  }
}
export const answered = value => Boolean(value) && !(value instanceof PageError);

// Calls `probe` until it returns something truthy. Returns the last result after `timeout` ms.
export async function until(probe, { timeout = 10000, interval = 50 } = {}) {
  const deadline = Date.now() + timeout;
  for (;;) {
    const result = await probe();
    if (answered(result) || Date.now() >= deadline) return result;
    await sleep(interval);
  }
}

// --- the service, called from the test itself (not from the page) ---
export const post = (path, data) => fetch(SERVICE + path, { method: "POST", headers: { ...DISPLAY, "Content-Type": "application/json" }, body: JSON.stringify(data) }).then(r => r.json());
// GET or POST of the service as the display, with the answer as it comes.
export const ask = (path, options = {}) => fetch(SERVICE + path, { ...options, headers: { ...DISPLAY, ...(options.headers || {}) } });

// Wraps window.fetch in the page: `mock` is the source of a function (path, json, options) => json | undefined
// that may replace the answer of the service (to imitate a device state the test machine does not have).
const fetchMock = mock => `window.__mock = ${mock};
  { const real = window.fetch; window.fetch = async (url, options) => { const response = await real(url, options);
    const path = String(url).split("?")[0]; let json; try { json = await response.clone().json(); } catch (e) { json = undefined; }
    const replaced = await window.__mock(path, json, options); if (replaced === undefined) return response;
    return new Response(JSON.stringify(replaced), {status: replaced && replaced.__status || 200, headers: {"Content-Type": "application/json"}}); }; }`;

// The protocol of a tab: `send` a command and wait for its answer, `on` an event.
async function protocol(target) {
  const socket = new WebSocket(target.webSocketDebuggerUrl);
  const waiting = new Map(), listeners = [];
  let lastId = 0;
  const page = { errors: [] };
  socket.onmessage = message => {
    const data = JSON.parse(message.data);
    if (data.id && waiting.has(data.id)) { waiting.get(data.id)(data); waiting.delete(data.id); }
    for (const [method, handler] of listeners) if (data.method === method) handler(data.params);
  };
  await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = () => reject(new Error("no connection to Chrome")); });
  page.send = (method, params = {}) => new Promise((resolve, reject) => {
    waiting.set(++lastId, data => (data.error ? reject(new Error(`${method}: ${data.error.message}`)) : resolve(data.result)));
    socket.send(JSON.stringify({ id: lastId, method, params }));
  });
  page.on = (method, handler) => listeners.push([method, handler]);
  page.close = async () => { socket.close(); await fetch(`${cdp()}/json/close/${target.id}`).catch(() => {}); };
  return page;
}

// Pairing, evaluating, the window and loading.
function basics(page) {
  let mockScript = null;
  // The browser is paired under every name of the frame. `unpair` makes it a stranger again.
  page.pair = () => Promise.all(COOKIE_HOSTS.map(domain => page.send("Network.setCookie", { name: "frame_device", value: DEVICE_COOKIE, domain, path: "/", httpOnly: true, sameSite: "Strict" })));
  page.unpair = () => Promise.all(COOKIE_HOSTS.map(domain => page.send("Network.deleteCookies", { name: "frame_device", domain })));
  // Evaluates an expression in the page (promises are awaited). An exception in the page fails the test file.
  page.js = async expression => {
    const result = await page.send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw new Error("in page: " + (result.exceptionDetails.exception?.description || result.exceptionDetails.text) + " <- " + expression.slice(0, 160));
    return result.result.value;
  };
  page.until = (expression, options) => until(() => page.js(expression), options);
  page.viewport = (w, h, isMobile = false) => page.send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: isMobile });
  page.touch = enabled => page.send("Emulation.setTouchEmulationEnabled", { enabled });
  // Loads a page and waits for the document and its fonts. What the page shows then is for the caller to wait for.
  page.navigate = async (address, { settle = 400 } = {}) => {
    await page.send("Page.navigate", { url: address });
    await page.until("document.readyState === 'complete'", { timeout: 6000 });
    await page.js("document.fonts.ready.then(() => 1)");
    await sleep(settle);
  };
  page.mock = async source => {
    if (mockScript) await page.send("Page.removeScriptToEvaluateOnNewDocument", { identifier: mockScript });
    mockScript = source ? (await page.send("Page.addScriptToEvaluateOnNewDocument", { source: fetchMock(source) })).identifier : null;
  };
}

// Touch, mouse and files.
function input(page) {
  // Centre of the nr-th visible element matching the selector (scrolled into view), or null.
  // `hits` tells whether a tap there would reach the element (nothing lies on top of it).
  page.center = (selector, nr = 0) => page.js(`(() => { const e = [...document.querySelectorAll(${JSON.stringify(selector)})].filter(x => x.getClientRects().length)[${nr}]; if (!e) return null;
    e.scrollIntoView({block: "nearest"}); const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2, top = document.elementFromPoint(x, y);
    return {x, y, w: r.width, h: r.height, hits: !!top && (e.contains(top) || top.contains(e))}; })()`);
  const located = async (selector, nr) => { const point = await page.center(selector, nr); if (!point) throw new Error("not found or not visible: " + selector); return point; };
  page.touchPoints = (type, points) => page.send("Input.dispatchTouchEvent", { type, touchPoints: points });
  // Both ends of a tap or click are handed to the browser in one go: a pause made here grows with
  // the load on the machine, and a finger that rests is no tap (a stepper counts on after 450 ms).
  page.tapXY = async (x, y, after = 500) => { await Promise.all([page.touchPoints("touchStart", [{ x, y }]), page.touchPoints("touchEnd", [])]); await sleep(after); };
  page.clickXY = async (x, y, after = 120) => {
    await Promise.all(["mousePressed", "mouseReleased"].map(type => page.send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 })));
    await sleep(after);
  };
  // Taps the element. Fails if it is missing, and records it as an error if something covers it.
  page.tap = async (selector, { nr = 0, after = 120 } = {}) => {
    const point = await located(selector, nr);
    if (!point.hits) page.errors.push("tap: covered " + selector);
    await page.tapXY(point.x, point.y, after);
  };
  page.click = async (selector, { nr = 0, after = 120 } = {}) => {
    const point = await located(selector, nr);
    await page.clickXY(point.x, point.y, after);
  };
  // Drags a slider by touch to a fraction 0..1 of its length.
  page.drag = async (selector, fraction) => {
    const m = await located(selector, 0), x1 = m.x - m.w / 2 + 14 + (m.w - 28) * fraction;
    await page.touchPoints("touchStart", [{ x: m.x, y: m.y }]);
    for (let i = 1; i <= 6; i++) { await page.touchPoints("touchMove", [{ x: m.x + (x1 - m.x) * i / 6, y: m.y }]); await sleep(20); }
    await page.touchPoints("touchEnd", []); await sleep(150);
  };
  page.chooseFiles = async (files, selector = "input[type=file]") => {
    const { result } = await page.send("Runtime.evaluate", { expression: `document.querySelector(${JSON.stringify(selector)})` });
    await page.send("DOM.setFileInputFiles", { files, objectId: result.objectId });
  };
}

// Errors of the page are noted. Nothing leaves the test machine: the picture of the mock news is
// answered here, anything else is refused and noted.
function guard(page) {
  page.on("Runtime.exceptionThrown", p => page.errors.push(p.exceptionDetails.exception?.description || p.exceptionDetails.text));
  page.on("Runtime.consoleAPICalled", p => { if (p.type === "error") page.errors.push("console.error: " + p.args.map(a => a.value ?? a.description).join(" ")); });
  page.on("Fetch.requestPaused", p => {
    if (p.request.url.startsWith("https://example.invalid/")) return page.send("Fetch.fulfillRequest", { requestId: p.requestId, responseCode: 200, responseHeaders: [{ name: "Content-Type", value: "image/jpeg" }], body: NEWS_IMAGE });
    externalRequests.push(p.request.url);
    return page.send("Fetch.failRequest", { requestId: p.requestId, errorReason: "BlockedByClient" });
  });
}

// Opens a new tab. Options: width, height, mobile, touch, url (null: stay on about:blank), mock (see fetchMock).
export async function connect({ width = 1280, height = 800, mobile = false, touch = true, url = null, mock = null } = {}) {
  const target = await (await fetch(`${cdp()}/json/new?about:blank`, { method: "PUT" })).json();
  const page = await protocol(target);
  basics(page);
  input(page);
  page.swipe = async (x0, y0, x1, y1, { steps = 8, ms = 160, after = 600 } = {}) => {
    await page.touchPoints("touchStart", [{ x: x0, y: y0 }]);
    for (let i = 1; i <= steps; i++) { await sleep(ms / steps); await page.touchPoints("touchMove", [{ x: x0 + (x1 - x0) * i / steps, y: y0 + (y1 - y0) * i / steps }]); }
    await page.touchPoints("touchEnd", []); await sleep(after);
  };
  guard(page);
  await page.send("Runtime.enable"); await page.send("Page.enable");
  await page.send("Fetch.enable", { patterns: [{ urlPattern: "https://*" }] });
  await page.touch(touch); await page.viewport(width, height, mobile);
  await page.pair();
  if (mock) await page.mock(mock);
  if (url) await page.navigate(url);
  return page;
}
