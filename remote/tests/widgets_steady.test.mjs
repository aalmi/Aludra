// variants: phone desktop
// Section "Widgets" holds still while the descriptions of the plugins come in (seen in a review:
// a plugin for elsewhere once stood above until its description came, then moved and took every
// row below it along, so a press in that moment hit the neighbouring row). The list is made from
// the state alone (`availability`, `icon`, `summary`), so it stands at once, with its links and
// the arrangement, and nothing moves when the descriptions arrive. Here the descriptions of
// every plugin wait until the test lets them go.
import { check, finish } from "../../tests/lib/checks.mjs";
import { openPage, sleep, state, VARIANT } from "./lib/page.mjs";

// A held answer ends when the page gives up on it, as a real fetch does.
const HOLD = `async (path, method, body, options) => {
  if (!path.endsWith("/describe")) return undefined;
  window.held = window.held || new Promise(done => (window.release = done));
  const givenUp = new Promise((_, fail) => options.signal.addEventListener("abort", () => fail(new DOMException("aborted", "AbortError"))));
  await Promise.race([window.held, givenUp]);
  return undefined;
}`;
const ORDER = `[...document.querySelectorAll(".page .row-name")].find(e => e.textContent.trim() === "Reihenfolge")`;
// Every place the row "Reihenfolge" takes from now on (window.orderTops), looked at after each
// change of the document (a hidden tab draws no frames to wait for).
const FOLLOW = `(() => {
  window.orderTops = [];
  const look = () => {
    const name = ${ORDER};
    if (!name) return;
    const top = Math.round(name.getBoundingClientRect().top + scrollY);
    if (!orderTops.includes(top)) orderTops.push(top);
  };
  new MutationObserver(look).observe(document, { subtree: true, childList: true, attributes: true, characterData: true });
  look();
  return 1; })()`;
const plugins = (await state()).plugins;
const page = await openPage(VARIANT, { path: "widgets", fake: { before: HOLD } });

await sleep(800);
await check("descriptions missing: every plugin that runs here has its row and leads to its page", () => page.count(".page .widget-row a.row"), plugins.filter(entry => entry.availability !== "elsewhere").length);
await check("... with the tile of the state", () => page.js("document.querySelectorAll('.page .widget-row .tile path').length > 10"), true);
await check("... and the arrangement stands below", () => page.js(`Boolean(${ORDER})`), true);
await page.js(FOLLOW);
await page.js("(window.release(), 1)");
await page.until("aludra.state.plugins.every(entry => aludra.descriptions.described(entry.id) || aludra.descriptions.problem(entry.id))", { timeout: 5000 });
await sleep(500);
await check('the descriptions there: "Reihenfolge" stayed where it was', () => page.js("orderTops.join()"), value => /^\d+$/.test(value));

await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
