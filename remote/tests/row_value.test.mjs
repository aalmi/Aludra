// A value that does not fit next to the name of its row goes below the name (the owner saw
// „Datum und Uhrzeit“ broken into „Uhr-zeit“ on a phone 402 wide). One that fits stays at the end
// of the line.
import { check, finish } from "../../tests/lib/checks.mjs";
import { openPage } from "./lib/page.mjs";

const page = await openPage("phone", { path: "general" });
// Of the row with this name: in how many lines its name stands, and where its value is.
const ROW = `(title => { const row = [...document.querySelectorAll(".page .row")].find(r => r.querySelector(".row-name").firstChild.textContent === title);
  const text = row.querySelector(".row-name").firstChild, range = document.createRange();
  range.selectNodeContents(text);
  const lines = new Set([...range.getClientRects()].map(r => Math.round(r.top))).size;
  const name = range.getBoundingClientRect(), value = row.querySelector(".row-value").getBoundingClientRect(), inside = row.getBoundingClientRect();
  const where = value.top >= name.bottom - 1 ? "below" : value.left >= name.right ? "beside" : "over";
  return [lines, where, where === "below" ? Math.round(value.left - name.left) : "", value.right <= inside.right, row.scrollWidth <= row.clientWidth].join(); })`;
const row = title => page.js(`${ROW}(${JSON.stringify(title)})`);

for (const [width, height] of [[402, 874], [390, 844], [320, 568]]) {
  await page.viewport(width, height, true);
  await check(`${width} wide: the name of the clock row stands in one line, its value below it at the same edge`, () => row("Datum und Uhrzeit"), "1,below,0,true,true");
  await check(`${width} wide: a short value stays at the end of the line of its name`, () => row("Freier Speicher"), "1,beside,,true,true");
  await check(`${width} wide: nothing is wider than the window`, () => page.sideways(), list => list.length === 0);
}
await page.viewport(1280, 800, false);
await check("with room for both, the value of the clock row stands next to its name", () => row("Datum und Uhrzeit"), "1,beside,,true,true");
await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
