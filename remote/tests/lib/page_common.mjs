// What both drivers of the page share: headless Chrome over the DevTools protocol (page.mjs)
// and Safari over WebDriver (webdriver_page.mjs). Everything here only needs `page.js`, an
// expression evaluated in the page. How a driver presses, types and loads is its own affair.
import { PageError, sleep } from "../../../tests/lib/cdp.mjs";

export const VIEWPORTS = { phone: [390, 844, true], small: [320, 568, true], desktop: [1280, 800, false] };
export const READY = "Boolean(window.aludra && window.aludra.state && document.querySelector('.sidebar'))";
export const CLICKABLE = "a, button, input";
export const quoted = value => JSON.stringify(value);

// In the page: the visible element that says `text` (its name, its label for screen readers or
// all of its text), among those matching `selector`. The page is searched before the list of
// the sections (which names the sections too).
export const FIND = `(text, selector) => [".detail", ".dialog", "body"].map(root => document.querySelector(root)).filter(Boolean)
  .map(root => [...root.querySelectorAll(selector)].filter(e => e.getClientRects().length).find(e => {
    const name = e.querySelector(".row-name");
    const said = name ? name.firstChild.textContent : e.textContent;
    return said.trim() === text || e.getAttribute("aria-label") === text || e.getAttribute("placeholder") === text;
  })).find(Boolean)`;

// Expressions for the element a user means: what says `text`, the nr-th visible match of a
// selector, a field of a stepper (direction -1: the first, +1: the second) and a text field.
export const finders = {
  saying: (text, within = CLICKABLE) => `(${FIND})(${quoted(text)}, ${quoted(within)})`,
  nth: (selector, nr = 0) => `[...document.querySelectorAll(${quoted(selector)})].filter(e => e.getClientRects().length)[${nr}]`,
  stepper: (title, direction) => `(row => row && row.querySelectorAll(".stepper button")[${direction < 0 ? 0 : 1}])((${FIND})(${quoted(title)}, ".row"))`,
  field: label => `((${FIND})(${quoted(label)}, "input") || (row => row && row.querySelector("input"))((${FIND})(${quoted(label)}, "label")))`,
};

// Wraps window.fetch in the page. `before(path, method, body, options)` may answer instead of the
// service ({status, body}), or never (a promise that ends only when `options.signal` aborts). `after(path, json)` may replace what the service answered, to
// imitate a state the test machine does not have. Both are sources of functions and return
// undefined to leave things as they are.
export const fakeScript = ({ before, after }) => `{
  const real = window.fetch, before = ${before || "() => undefined"}, after = ${after || "() => undefined"};
  const answer = (status, body) => new Response(JSON.stringify(body), {status, headers: {"Content-Type": "application/json"}});
  window.fetch = async (url, options = {}) => {
    const path = String(url).split("?")[0];
    const early = await before(path, options.method || "GET", options.body ? JSON.parse(options.body) : null, options);
    if (early !== undefined) return answer(early.status || 200, early.body);
    const response = await real(url, options);
    let json;
    try { json = await response.clone().json(); } catch (error) { return response; }
    const replaced = await after(path, json);
    return replaced === undefined ? response : answer(response.status, replaced);
  };
}`;

// A look at the page that fails (an element is not there yet) ends the test no more than an
// answer does: a check that waits asks again. It gives a PageError, which no check takes.
const FAILED_IN_PAGE = "aludraTestFailedInPage";
export const forgiving = evaluate => async expression => {
  const value = await evaluate(`(() => { try { return (${expression}); } catch (error) { return {${FAILED_IN_PAGE}: String(error.message)}; } })()`);
  return value && typeof value === "object" && FAILED_IN_PAGE in value ? new PageError(value[FAILED_IN_PAGE]) : value;
};

// The address and the waiting times of the page.
export function steer(page) {
  // Goes to a page by its address, as a link or a bookmark would.
  page.go = async to => {
    await page.js(`location.hash = ${quoted(`#/${to}`)}`);
    await sleep(80);
  };
  page.path = () => page.js("decodeURIComponent(location.hash.replace(/^#\\/?/, ''))");
  // Shortens waiting times of the page (js/timing.js) for a test.
  page.timing = overrides => page.js(`import(new URL("timing.js", document.querySelector("script[type=module]").src)).then(module => { Object.assign(module.TIMING, ${JSON.stringify(overrides)}); return 1; })`);
  // Two presses in the same moment (a double tap that is faster than any answer of the frame).
  // Two presses in the same moment (a double tap faster than any answer of the frame). Waits for
  // the element as `press` does, since a click on what is not there yet would be no click.
  page.pressTwice = async (text, within = CLICKABLE) => {
    const finder = finders.saying(text, within);
    await page.until(`Boolean(${finder})`, { timeout: 5000 });
    return page.js(`(e => { e.click(); e.click(); })(${finder})`);
  };
}

// What the page shows, read as a user reads it.
export function read(page) {
  page.title = () => page.js("(document.querySelector('.detail .bar-title') || {textContent: ''}).textContent");
  page.text = selector => page.js(`(e => e ? e.textContent.trim() : null)(document.querySelector(${quoted(selector)}))`);
  page.texts = selector => page.js(`[...document.querySelectorAll(${quoted(selector)})].filter(e => e.getClientRects().length).map(e => e.textContent.trim())`);
  page.count = selector => page.js(`[...document.querySelectorAll(${quoted(selector)})].filter(e => e.getClientRects().length).length`);
  page.notice = () => page.text(".notice");
  // The visible row with this name: {value, subtitle, off, checked, href, tag, kind}, {} if there is none.
  page.row = title => page.js(`(e => e ? {
      value: (e.querySelector(".row-value, .stepper-value") || {textContent: ""}).textContent,
      subtitle: (e.querySelector(".row-subtitle") || {textContent: ""}).textContent,
      off: e.classList.contains("is-off"), checked: e.getAttribute("aria-checked"),
      href: e.getAttribute("href"), tag: e.localName, kind: e.className } : {})(${finders.saying(title, ".row")})`);
  // The names of the visible rows of the page that have one.
  page.rows = () => page.js(`[...document.querySelectorAll(".page .row .row-name")].filter(e => e.getClientRects().length).map(e => e.firstChild.textContent.trim())`);
  page.focused = () => page.js(`(e => e ? {tag: e.localName, text: (e.getAttribute("aria-label") || ((e.querySelector(".row-name") || e).firstChild || {textContent: ""}).textContent || "").trim(), className: e.className} : null)(document.activeElement)`);
  // Nothing may be wider than the window: the page never scrolls sideways.
  page.sideways = () => page.js(`[document.documentElement, document.body, ...document.querySelectorAll(".scroll, .column, .group, .row")].filter(e => e.getClientRects().length && e.scrollWidth > e.clientWidth + 1).map(e => e.className || e.localName)`);
}
