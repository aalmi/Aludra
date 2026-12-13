// variants: phone desktop
// photos: 60
// Choosing photos and captioning them holds still (the owner saw the page jump and flicker on
// an iPhone): the tiles stay under the finger when the bar of the selection comes and goes,
// the fields of the caption are not touched while states arrive, the grid comes back with the
// tiles it had, and a page of another version is not loaded anew while photos are chosen.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { api, openPage, post, sleep, VARIANT } from "./lib/page.mjs";

// After an update the frame names another version of the page (window.updated).
const OTHER_VERSION = `(path) => (path === "/" && window.updated ? {body: "<script type=module src=/remote/0123456789ab/js/main.js></script>"} : undefined)`;
const page = await openPage(VARIANT, { path: "photos/manage", fake: { before: OTHER_VERSION } });
const scrollTo = top => page.js(`(document.querySelector(".page").scrollTop = ${top}, 1)`);
const tileTop = nr => page.js(`Math.round(document.querySelectorAll(".photo")[${nr}].getBoundingClientRect().top)`);
const barTop = () => page.js("(bar => bar && Math.round(bar.getBoundingClientRect().top - document.querySelector('.page').getBoundingClientRect().top))(document.querySelector('.selection-bar'))");
const tile = nr => page.pressSelector(".photo", { nr });
await page.until("document.querySelectorAll('.photo').length === 60", { timeout: 10000 });

// ----- the bar of the selection comes and goes: the tiles stay where they are -----
// Safari does not hold what is in view when something above it grows. Chrome does, except at
// the top of a page. Both ways the page has to do it.
for (const [browser, anchor] of [["as in Safari", "none"], ["as in Chrome", "auto"]]) {
  await page.js(`(document.querySelector(".page").style.overflowAnchor = "${anchor}", 1)`);
  for (const [where, top, nr] of [["further down", 900, 30], ["at the top", 0, 1]]) {
    await scrollTo(top);
    await sleep(150);
    const before = await tileTop(nr);
    await tile(nr);
    await check(`${browser}, ${where}: the bar of the selection stands at the top of the page`, barTop, 0);
    await check(`... and the tile tapped stays under the finger`, () => tileTop(nr), before);
    await tile(nr);
    await check(`... also when the selection ends`, async () => [await page.count(".selection-bar"), await tileTop(nr)].join(), `0,${before}`);
  }
}
await page.js(`(document.querySelector(".page").style.overflowAnchor = "", 1)`);

// ----- the page of the caption while states arrive -----
const WATCH = `(() => {
  const name = n => n.nodeType === 1 ? n.localName + (n.getAttribute("class") ? "." + n.getAttribute("class").split(" ")[0] : "") : "#text";
  window.changes = [];
  new MutationObserver(records => {
    for (const r of records) {
      for (const n of r.removedNodes) changes.push("removed " + name(n));
      for (const n of r.addedNodes) changes.push("added " + name(n));
      if (r.type === "attributes") changes.push(r.attributeName + " of " + name(r.target));
      if (r.type === "characterData") changes.push("text of " + name(r.target.parentNode || r.target));
    }
  }).observe(document.querySelector(".detail"), { subtree: true, childList: true, attributes: true, characterData: true });
  return 1; })()`;
const thumbnails = () => page.requestsTo("size=thumb").length;
await scrollTo(900);
await sleep(300);
await tile(30);
await tile(31);
await page.js("(window.tilesBefore = [...document.querySelectorAll('.photo')], 1)");
const fetched = thumbnails();
await page.press("Beschriften");
await check("the page for the caption of two photos", () => page.title(), "2 Fotos beschriften");
await page.js(WATCH);
await page.pressSelector(".page input");
await page.js("(window.placeField = document.activeElement, 1)");
await page.send("Input.insertText", { text: "Kiel" });
const interval = (await api("/api/v2/state")).slideshow.interval_s;
for (const step of [1, 2, 0]) {
  await post("/api/v2/settings", { interval_s: interval + step });
  await page.until(`window.aludra.state.slideshow.interval_s === ${interval + step}`, { timeout: 5000 });
  await page.js("(window.dispatchEvent(new Event('resize')), 1)");
  await sleep(150);
}
await ok("states arrived and the keyboard came: nothing of the page was touched", (await page.js("window.changes.join()")) === "", await page.js("window.changes.join()"));
await check("... the field keeps the focus and what was typed", () => page.js("document.activeElement === window.placeField && window.placeField.value"), "Kiel");
await page.press("Übernehmen");
await check("stored and told, back at the grid", async () => [await page.notice(), await page.title()].join("|"), "Beschriftung übernommen für 2 Fotos.|Fotos im Gerät");
await check("the frame holds the place", async () => (await api("/api/v2/photos")).photos.filter(photo => photo.place === "Kiel").length, 2);
await check("the grid comes back with the tiles it had", () => page.js("(now => now.length === 60 && now.every((tile, nr) => tile === window.tilesBefore[nr]))([...document.querySelectorAll('.photo')])"), true);
await sleep(500);
await ok("... and fetches no picture again", thumbnails() === fetched, thumbnails() - fetched);

// ----- another version of the page while photos are chosen -----
const reloaded = () => page.js("!window.updated && Boolean(window.aludra && window.aludra.state)");
const showAgain = () => page.js("(document.dispatchEvent(new Event('visibilitychange')), 1)");
await tile(30);
await page.js("(window.updated = true, 1)");
await showAgain();
await sleep(800);
await ok("another version while a photo is chosen: the page stays, with its selection", !(await reloaded()) && (await page.count(".selection-bar")) === 1);
await page.press("Beschriften");
await sleep(800);
await check("... also on the page of the caption, before a field is touched", async () => [await reloaded(), await page.title()].join("|"), "false|1 Foto beschriften");
await page.key("Escape");
await page.press("Aufheben");
await check("nothing chosen any more: the page is loaded anew", reloaded, true, { timeout: 5000 });

await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
