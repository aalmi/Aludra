// variants: phone desktop
// photos: 2000
// A frame with 2000 photos in the device: the grid must come up without fetching every
// thumbnail, a tap must only cost what it changes, and deleting must work beyond the batch
// size of the service (1000 ids per request), and so must captioning.
import { check, finish, ok, steady } from "../../tests/lib/checks.mjs";
import { openPage, state, VARIANT } from "./lib/page.mjs";

const TOTAL = 2000;
const page = await openPage(VARIANT, { path: "photos/manage" });
const thumbnails = () => page.requestsTo("size=thumb").length;
const loaded = () => page.js("[...document.querySelectorAll('.photo img')].filter(i => i.hasAttribute('src')).length");

await check("all 2000 photos are in the grid", () => page.count(".photo"), TOTAL, { timeout: 30000 });
await check("the list was read in pages of 500", () => page.requestsTo("/api/v2/photos?offset=").map(request => new URL(request.url).searchParams.get("offset")).join(), "0,500,1000,1500");
await check("... and not once more for the photos of the card", () => page.requestsTo("/api/v2/photos?offset=").length, 4);
const first = await steady(thumbnails);
await ok("only the thumbnails near the visible part were fetched", first > 0 && first < 120, first);
await check("the visible ones are loaded", () => page.js("[...document.querySelectorAll('.photo img')].slice(0, 6).every(i => i.complete && i.naturalWidth > 0)"), true);

// A tap: measured in the page, from the tap to the finished drawing.
const taps = await page.js(`(async () => {
  const tiles = document.querySelectorAll(".photo"), times = [];
  for (let nr = 0; nr < 20; nr += 1) {
    const start = performance.now();
    tiles[nr * 7].click();
    await new Promise(resolve => setTimeout(resolve, 0));
    times.push(performance.now() - start);
  }
  return times.sort((a, b) => a - b);
})()`);
console.log(`note: selecting one of ${TOTAL} photos took ${taps[10].toFixed(1)} ms (median), ${taps[19].toFixed(1)} ms (slowest of 20) in headless Chrome on this machine`);
await ok("selecting a photo among 2000 takes a few milliseconds", taps[10] < 50, taps[10]);
await check("twenty photos are selected", () => page.text(".selection-bar p"), "20 Fotos ausgewählt");

// Scrolling: the bar stays in view, further thumbnails are fetched as they come near.
await page.js("document.querySelector('.page').scrollTop = 30000");
await check("the selection bar sticks to the top while the grid scrolls", () => page.js("(b => Math.round(b.getBoundingClientRect().top - document.querySelector('.page').getBoundingClientRect().top))(document.querySelector('.selection-bar'))"), 0);
await check("thumbnails further down are fetched when they come into view", thumbnails, now => now > first);
const later = await steady(loaded);
await ok("... and still by far not all of them", later < 400, later);
await check("the grid does not push anything sideways", () => page.sideways(), list => list.length === 0);

// Leaving and coming back keeps the place in the list.
const position = await page.js("document.querySelector('.page').scrollTop");
await page.press("Beschriften");
await check("the caption page for twenty photos", () => page.title(), "20 Fotos beschriften");
await page.pressSelector(".bar-button");
await check("back at the grid, at the place it was left", () => page.js("document.querySelector('.page').scrollTop"), position);

// Deleting more than one batch.
await page.press("Aufheben");
await page.js("document.querySelectorAll('.photo').forEach((tile, nr) => { if (nr < 1500) tile.click(); })");
await check("1500 photos selected", () => page.text(".selection-bar p"), "1.500 Fotos ausgewählt");

// Captioning more than one batch: sent in two requests as well (the service takes 1000 ids).
await page.press("Beschriften");
await page.type("Ort", "Testort");
await page.press("Übernehmen");
await check("1500 photos captioned", () => page.notice(), "Beschriftung übernommen für 1.500 Fotos.", { timeout: 30000 });
await ok("... in two requests", page.requestsTo("/api/v2/photos/caption", "POST").length === 2);
// The page leads back through the history of the browser, which takes a moment longer than the
// notice: until then there is no tile to press.
await check("... and the page leads back to the grid", async () => [await page.title(), await page.count(".photo")].join(), `Fotos im Gerät,${TOTAL}`);
await page.js("document.querySelectorAll('.photo').forEach((tile, nr) => { if (nr < 1500) tile.click(); })");
await check("1500 photos selected again", () => page.text(".selection-bar p"), "1.500 Fotos ausgewählt");
await page.press("Löschen");
await check("the question names the number", () => page.text(".dialog-title"), "1.500 Fotos löschen?");
await page.press("Löschen", { within: ".dialog button" });
await check("500 photos are left in the frame and in the grid", async () => [(await state()).slideshow.photos.internal, await page.count(".photo")].join(), "500,500", { timeout: 60000 });
await ok("sent in two requests", page.requestsTo("/api/v2/photos/delete", "POST").length === 2);

await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
