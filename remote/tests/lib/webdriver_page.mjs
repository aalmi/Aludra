// Drives the page for phone and computer in Safari through WebDriver (safaridriver), with the
// interface of page.mjs as far as the tests marked `// browsers: ... safari` use it
// (remote/tools/safari_check.py starts them). What WebDriver cannot do differently from the
// DevTools protocol:
// - no script before the page's own: what the test watches (requests, console.error) and a fake
//   of fetch are put into the page right after it loaded, and a fake then asks for the whole
//   state once. Errors, rejected promises and refusals of the Content-Security-Policy from the
//   start on come from the guard of the page (js/guard.js, the first script it runs). What is
//   left unseen: a console.error and a request during the start, and anything that happens
//   before the guard runs (the parsing of index.html, a refused style in its head).
// - no log of the browser: errors are collected in the page (see above).
// - presses are clicks of WebDriver (it scrolls the element into view and refuses one that
//   something covers), typing goes through the keys of WebDriver.
// - on the iPhone of the simulator a tap of WebDriver ends in touch and pointer events but no
//   click (Simulator with iOS 26.2): a press there is a click in the page on the element, after
//   checking that nothing covers it. The keys of WebDriver only send `keydown`, no text: the text
//   is inserted as the keyboard of the phone does it (`insertText`, with beforeinput and input),
//   and Enter submits the form of the field as the return key of that keyboard does.
import { DEVICE_COOKIE, REMOTE, sleep, until } from "../../../tests/lib/cdp.mjs";
import { startSession } from "../../../tests/lib/webdriver.mjs";
import { CLICKABLE, fakeScript, finders, forgiving, read, READY, steer, VIEWPORTS } from "./page_common.mjs";

const WEBDRIVER = process.env.ALUDRA_TEST_WEBDRIVER;
// Safari on the Mac, or with {"platformName": "iOS", "safari:useSimulator": true, ...} Mobile
// Safari on a booted iPhone of the iOS Simulator (its window has the size of the device).
const CAPABILITIES = JSON.parse(process.env.ALUDRA_TEST_WEBDRIVER_CAPABILITIES || '{"browserName": "safari"}');
const IPHONE = CAPABILITIES.platformName === "iOS";
const COOKIE = "frame_device";
// An address of the frame that answers without starting anything (no pairing code): the cookie
// can only be set while a document of its host is open.
const QUIET_ADDRESS = `${REMOTE}api/v2/state`;

// Notes in the page what the driver of Chrome learns from the browser: errors, what the
// Content-Security-Policy refused, and requests (fetch and XMLHttpRequest. The event stream is
// left out, as a fake answer is). Errors and refusals from the start on are what js/guard.js
// noted (window.aludraErrors, the same list from then on). Without the guard (a document that
// is not the page) the watcher listens itself, from now on.
const WATCHER = `(() => { if (window.testWatch) return 1;
  const watch = window.testWatch = {errors: window.aludraErrors || [], requests: []};
  const said = value => (value && value.message ? [value.message, value.stack].filter(Boolean).join(" | ") : String(value));
  if (!window.aludraErrors) {
    window.addEventListener("error", event => { if (event instanceof ErrorEvent) watch.errors.push(said(event.error || event.message)); });
    window.addEventListener("unhandledrejection", event => watch.errors.push("unhandled rejection: " + said(event.reason)));
    document.addEventListener("securitypolicyviolation", event => watch.errors.push("refused by the Content-Security-Policy: " + event.violatedDirective + " " + event.blockedURI));
  }
  const error = console.error;
  console.error = (...args) => { watch.errors.push("console.error: " + args.map(said).join(" ")); error.apply(console, args); };
  const note = (url, method, body) => watch.requests.push({url: new URL(String(url), location.href).href, method: (method || "GET").toUpperCase(), body: typeof body === "string" ? body : ""});
  const real = window.fetch;
  window.fetch = (url, options = {}) => { note(url, options.method, options.body); return real(url, options); };
  const open = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function (method, url) { note(url, method, ""); return open.apply(this, arguments); };
  return 1; })()`;

// Errors and requests of the documents before this one, and of this one.
function watch(page, session) {
  const earlier = { errors: [], requests: [] };
  page.errors = [];
  const current = async () => (await session.evaluate("window.testWatch || {errors: [], requests: []}")).value || { errors: [], requests: [] };
  // Before a document is left: what it noted is kept.
  page.harvest = async () => {
    const noted = await current().catch(() => ({ errors: [], requests: [] }));
    earlier.errors.push(...noted.errors);
    earlier.requests.push(...noted.requests);
  };
  page.pageErrors = async () => [...page.errors, ...earlier.errors, ...(await current()).errors];
  page.requestsTo = async (part, method = "") => [...earlier.requests, ...(await current()).requests]
    .filter(request => request.url.includes(part) && (!method || request.method === method));
}

// Evaluating, loading, the address and history.
function load(page, session) {
  let faked = null;
  page.js = forgiving(async expression => {
    const result = await session.evaluate(expression);
    if (result && result.error) throw new Error(`in page: ${result.error} <- ${expression.slice(0, 160)}`);
    return result ? result.value : undefined;
  });
  page.until = (expression, options) => until(() => page.js(expression), options);
  // After every load: the watcher, then the fake around it (an answer of the fake is no request).
  const prepare = async () => {
    await session.evaluate(WATCHER);
    if (!faked) return;
    await session.evaluate(`(() => { ${fakeScript(faked)} return 1; })()`);
    await page.js("window.aludra && window.aludra.connection.refresh({whole: true}).then(() => 1)");
  };
  page.navigate = async (address, { settle = 400 } = {}) => {
    await page.harvest();
    await session.navigate(address);
    await page.until("document.readyState === 'complete'", { timeout: 6000 });
    await prepare();
    await page.js("document.fonts.ready.then(() => 1)");
    await sleep(settle);
  };
  // Takes effect with the next load, and null removes it.
  page.fake = async next => { faked = next; };
  // Loads the page anew. With a fake it starts at the beginning and then goes to `to`, so that
  // the page asks for what is faked only after the fake stands.
  page.load = async (to = "") => {
    await page.navigate("about:blank", { settle: 0 });
    await page.navigate(REMOTE + (to && !faked ? `#/${to}` : ""), { settle: 0 });
    await page.until(READY, { timeout: 10000 });
    if (to && faked) await page.go(to);
  };
}

// History and pairing.
function visit(page, session) {
  // The buttons of Safari. On the iPhone of the simulator through the page: its presses are no
  // taps (see pressing), and Safari's own buttons skip entries that came without a tap.
  const history = step => (IPHONE ? page.js(`(history.go(${step}), 1)`) : step < 0 ? session.back() : session.forward());
  page.back = async () => { await history(-1); await sleep(150); };
  page.forward = async () => { await history(1); await sleep(150); };
  page.pair = async () => {
    await page.navigate(QUIET_ADDRESS, { settle: 0 });
    await session.addCookie({ name: COOKIE, value: DEVICE_COOKIE, path: "/", httpOnly: true, sameSite: "Strict" });
  };
  page.unpair = () => session.deleteCookie(COOKIE);
}

// The element an expression in the page finds (waiting for it), as a reference of WebDriver.
const elementOf = session => async (finder, what) => {
  const found = await until(() => session.execute(`return ${finder} || null;`).catch(() => null), { timeout: 5000 });
  if (!found) throw new Error(`not found or not visible: ${what}`);
  return found;
};

// Presses as a user does: a click of WebDriver on the Mac, a click in the page on the iPhone.
function pressing(page, session) {
  const element = elementOf(session);
  const pressAt = async (finder, what, after = 120) => {
    const found = await element(finder, what);
    if (IPHONE) await tapInPage(found, what);
    else {
      try {
        await session.click(found);
      } catch (error) {
        if (error.code !== "element click intercepted") throw error;
        page.errors.push(`covered: ${what}`);
        await session.execute("arguments[0].click();", [found]);
      }
    }
    await sleep(after);
  };
  // The iPhone of the simulator: a click in the page where the finger would land, if nothing
  // covers the element there.
  const tapInPage = async (found, what) => {
    const hits = await session.execute(`const e = arguments[0]; e.scrollIntoView({block: "center"});
      const r = e.getBoundingClientRect(), top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      return Boolean(top) && (e.contains(top) || top.contains(e));`, [found]);
    if (!hits) page.errors.push(`covered: ${what}`);
    if (await session.execute("return arguments[0].disabled === true;", [found])) throw new Error(`disabled: ${what}`);
    await session.execute("arguments[0].click();", [found]);
  };
  page.press = (text, { within = CLICKABLE, after = 120 } = {}) => pressAt(finders.saying(text, within), text, after);
  page.pressSelector = (selector, { nr = 0, after = 120 } = {}) => pressAt(finders.nth(selector, nr), selector, after);
  page.step = (title, direction, options) => pressAt(finders.stepper(title, direction), `stepper of ${title}`, (options && options.after) || 120);
}

// Types, keys and files as a user does.
function typing(page, session) {
  const element = elementOf(session);
  // Types into the field that says `label`. What stood in it before is replaced.
  page.type = async (label, text) => {
    const field = await element(finders.field(label), `field ${label}`);
    await session.execute(`const e = arguments[0]; e.value = ""; e.dispatchEvent(new Event("input", {bubbles: true}));`, [field]);
    if (IPHONE) await session.execute(`arguments[0].focus(); if (arguments[1]) document.execCommand("insertText", false, arguments[1]);`, [field, text]);
    else {
      await session.click(field);
      if (text) await session.sendKeys(field, text);
    }
    await sleep(60);
  };
  page.key = async (key, options) => {
    await session.key(key, options);
    if (IPHONE && key === "Enter") await session.execute("const form = document.activeElement && document.activeElement.form; if (form) form.requestSubmit();");
    await sleep(80);
  };
  page.chooseFiles = async (files, selector = "input[type=file]") => session.sendKeys(await element(`document.querySelector(${JSON.stringify(selector)})`, selector), files.join("\n"));
  page.screenshot = () => session.screenshot();
}

// Sets the window so that the page gets `width` x `height` (the bars of Safari take some).
async function fit(session, width, height) {
  await session.windowRect({ x: 0, y: 0, width, height });
  const [innerWidth, innerHeight] = await session.execute("return [innerWidth, innerHeight];");
  await session.windowRect({ x: 0, y: 0, width: 2 * width - innerWidth, height: 2 * height - innerHeight });
}

// Opens Safari with the page, paired. `kind`: phone, small or desktop (on the Mac. An iPhone is
// a phone of its own size). `fake`: see fakeScript. Safari allows one session at a time: close
// the page before opening the next.
export async function openPage(kind = "phone", { path = "", fake = null } = {}) {
  const session = await startSession(WEBDRIVER, CAPABILITIES);
  const page = { kind, close: () => session.close() };
  watch(page, session);
  load(page, session);
  visit(page, session);
  steer(page);
  read(page);
  pressing(page, session);
  typing(page, session);
  await session.navigate("about:blank");
  if (session.capabilities.setWindowRect) await fit(session, ...VIEWPORTS[kind]);
  await page.pair();
  await page.fake(fake);
  await page.load(path);
  return page;
}
