// variants: phone desktop
// The frame of the page: the six sections, what stands behind them, the way in and back, and
// the two layouts.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { foreignRequests, openPage, state, VARIANT } from "./lib/page.mjs";

const SECTIONS = ["Fotos", "Diashow", "Anzeige & Helligkeit", "Widgets", "WLAN", "Allgemein"];
const PATHS = ["photos", "slideshow", "display", "widgets", "wifi", "general"];
const narrow = VARIANT === "phone";
const page = await openPage(VARIANT);
const service = await state();

await check("the list names the six sections in their order", () => page.texts(".sidebar .row-name"), names => names.join("|") === SECTIONS.join("|"));
await check("three groups of two", () => page.js("[...document.querySelectorAll('.sidebar .group')].map(g => g.children.length).join()"), "2,2,2");
await check("behind Fotos stands their number", async () => (await page.row("Fotos")).value, String(service.slideshow.photos.count));
await check("behind WLAN stands that the test machine has no adapter", async () => (await page.row("WLAN")).value, "Nicht vorhanden");
await check("every section carries its drawing", () => page.count(".sidebar .tile svg"), 6);
await check("the document says its language", () => page.js("document.documentElement.lang"), "de");
await check("the title of the window", () => page.js("document.title"), "Aludra");

if (narrow) {
  await check("phone: one column, the list first", () => page.js("[document.querySelector('.sidebar').getClientRects().length, document.querySelector('.detail').getClientRects().length].join()"), "1,0");
  await check("phone: arrows at the end of the rows", () => page.count(".sidebar .chevron"), 6);
  await check("phone: no section is marked", () => page.count(".sidebar [aria-current]"), 0);
} else {
  await check("computer: list and page side by side, list 300 wide", () => page.js("[document.querySelector('.sidebar').offsetWidth, document.querySelector('.detail').getClientRects().length].join()"), "300,1");
  await check("computer: opens with Fotos, marked in the list", async () => [await page.title(), await page.text(".sidebar [aria-current=page] .row-name")].join(), "Fotos,Fotos");
  await check("computer: no arrows in the list, no way back on a section", async () => [await page.count(".sidebar .chevron"), await page.count(".bar-button")].join(), "0,0");
  await check("computer: the content is at most 620 wide and centred", () => page.js("(c => [c.offsetWidth, Math.round(c.getBoundingClientRect().left - document.querySelector('.detail').getBoundingClientRect().left - (document.querySelector('.detail').offsetWidth - 620) / 2)].join())(document.querySelector('.column'))"), "620,0");
}

for (const [index, name] of SECTIONS.entries()) {
  await page.press(name, { within: ".sidebar a" });
  await check(`${name}: opens with its title`, () => page.title(), name);
  await check(`${name}: the address names the page`, () => page.path(), PATHS[index]);
  await check(`${name}: nothing is wider than the window`, () => page.sideways(), list => list.length === 0);
  if (narrow) {
    await check(`${name}: the way back is offered`, () => page.count(".bar-button"), 1);
    await page.pressSelector(".bar-button");
    await check(`${name}: back at the list`, () => page.path(), "");
  } else {
    await check(`${name}: marked in the list`, () => page.text(".sidebar [aria-current=page] .row-name"), name);
  }
}

// The back button of the browser and a reload do what one expects.
await page.press("Widgets", { within: ".sidebar a" });
await page.press("Große Fläche");
await check("a page below a section opens", () => page.title(), "Große Fläche");
await check("its way back names the page above", () => page.text(".bar-button"), "Widgets");
await page.js("history.back()");
await check("the back button of the browser leads to the page above", () => page.title(), "Widgets");
await page.go("widgets/main-area");
await page.load("widgets/main-area");
await check("an address leads straight to its page (reload, bookmark)", () => page.title(), "Große Fläche");
await page.go("widgets/nothing/here");
await check("an address that names no page is cut back to the last page that exists", () => page.path(), "widgets");
await page.go("unbekannt");
await check("an unknown section leads to the top", () => page.path(), "");

await ok("the page asked nobody but the frame", (await foreignRequests(page)).length === 0, foreignRequests(page));
await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
