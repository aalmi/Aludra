// A search of a plugin the frame is too busy for (it searches at most twice at a time, and the
// searches given up on the page may still be running there) is asked once more
// after a pause. Busy again, that is told. The answers of the frame are replaced in the page:
// the next `window.busySearches` searches get 503 "busy". `window.searches` counts them all.
import { check, finish } from "../../tests/lib/checks.mjs";
import { openPage, post } from "./lib/page.mjs";

const BEFORE = `path => {
  if (!path.endsWith("/search")) return undefined;
  window.searches = (window.searches || 0) + 1;
  if (!(window.busySearches > 0)) return undefined;
  window.busySearches -= 1;
  return {status: 503, body: {error: {code: "busy", message: null}}};
}`;

await post("/api/v2/plugins/every", { enabled: true });
const page = await openPage("phone", { path: "widgets/p:every", fake: { before: BEFORE } });
const statusText = () => page.text(".page .status");
const searches = () => page.js("window.searches || 0");
const search = async text => {
  await page.type(await page.js("document.querySelector('.search input').placeholder"), text);
};

await page.press("Straße");
await check("the search page is open", () => page.title(), "Straße");
await page.js("(window.busySearches = 1, 1)");
await search("markt");
await check("busy once: asked once more, the hits come", () => page.rows(), rows => rows.join("|") === "Markt Energie|Markt Logistik", { timeout: 8000 });
await check("... after one more question", searches, 2);

await page.js("(window.busySearches = 2, 1)");
await page.press("Suchen");
await check("busy twice: that is told", statusText, "Aludra sucht gerade schon. Bitte gleich noch einmal versuchen.", { timeout: 8000 });
await check("... and not asked a third time", searches, 4);
await page.press("Suchen");
await check("asked by hand again, the hits come", () => page.rows(), rows => rows.join("|") === "Markt Energie|Markt Logistik", { timeout: 8000 });
await finish(page);
