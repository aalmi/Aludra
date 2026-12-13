// variants: phone desktop
// photos: 6
// After a tap the page changes only what the tap changed (the owner saw it flicker on an
// iPhone after every action): drawing again without a change touches nothing, a switch
// changes its own row only, the grid of the photos is never taken out of the document and its
// pictures are not loaded again.
import { check, finish } from "../../tests/lib/checks.mjs";
import { api, openPage, post, sleep, VARIANT } from "./lib/page.mjs";

const page = await openPage(VARIANT);

// Records every change of the document from now on (window.changes), as short descriptions.
const WATCH = `(() => {
  const name = n => n.nodeType === 1 ? n.localName + (n.getAttribute("class") ? "." + n.getAttribute("class").split(" ")[0] : "") : "#text";
  window.changes = [];
  if (window.watcher) window.watcher.disconnect();
  window.watcher = new MutationObserver(records => {
    for (const r of records) {
      if (r.type === "childList") {
        for (const n of r.removedNodes) changes.push("removed " + name(n));
        for (const n of r.addedNodes) changes.push("added " + name(n));
      } else if (r.type === "attributes") changes.push(r.attributeName + " of " + name(r.target));
      else changes.push("text of " + name(r.target.parentNode || r.target));
    }
  });
  window.watcher.observe(document, { subtree: true, childList: true, attributes: true, characterData: true });
  return 1; })()`;
const watch = () => page.js(WATCH);
const changes = async () => [...new Set(await page.js("window.changes"))].join(", ");
const renderAgain = async () => {
  await watch();
  await page.js("(window.aludra.render(), 1)");
  await sleep(300);
  return changes();
};

// ----- drawing again without a change -----
for (const path of ["slideshow", "display", "photos/manage", "widgets/p:every"]) {
  await page.go(path);
  await sleep(500);
  await check(`${path}: drawing again changes nothing`, renderAgain, "");
}

// ----- a switch -----
await page.go("slideshow");
await sleep(500);
await watch();
await page.press("Zufällige Reihenfolge");
await sleep(1500);
await check("a switch changes nothing but its own state, also when the frame answers", changes, "aria-checked of button.row");

// ----- the grid of the photos -----
const GRID = `(() => {
  window.gridGone = 0;
  window.loads = 0;
  const grid = document.querySelector(".photo-grid");
  new MutationObserver(records => {
    for (const r of records) for (const n of r.removedNodes) if (n === grid || (n.nodeType === 1 && n.matches(".photo"))) window.gridGone += 1;
    for (const r of records) if (r.type === "attributes" && r.attributeName === "src") window.loads += 1;
  }).observe(document, { subtree: true, childList: true, attributes: true });
  return 1; })()`;
const gridTouched = () => page.js("[window.gridGone, window.loads].join()");
await page.go("photos/manage");
await page.until("document.querySelectorAll('.photo img[src]').length === 6", { timeout: 5000 });
await page.js(GRID);
await page.pressSelector(".photo", { nr: 0 });
await check("the first photo chosen: the bar appears", () => page.count(".selection-bar"), 1);
await check("... the grid stays in the document and no picture is loaded again", gridTouched, "0,0");
await page.pressSelector(".photo", { nr: 0 });
await check("chosen no more: the hint is back", () => page.count(".photo-hint"), 1);
await check("... the grid still stands, no picture loaded again", gridTouched, "0,0");

const photos = (await api("/api/v2/photos")).photos.filter(photo => photo.source === "internal");
await post("/api/v2/photos/delete", { ids: [photos[photos.length - 1].id] });
await check("a photo deleted elsewhere: its tile goes", () => page.count(".photo"), 5, { timeout: 8000 });
await check("... the tiles of the others stay where they are, their pictures are not loaded again", gridTouched, "1,0");

await finish(page);
