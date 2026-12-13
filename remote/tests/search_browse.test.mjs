// A search that makes suggestions (`browse`): the test plugin `suggesting`
// (display/tests/plugins/suggesting, shared with the tests of the tablet) suggests three sources
// as soon as its search opens, each with a second line (`note`). A search without `browse`
// (`every`, Straße) still waits for the first letters.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { openPage, plugin, post } from "./lib/page.mjs";

await post("/api/v2/plugins/suggesting", { enabled: true });
await post("/api/v2/plugins/every", { enabled: true });
const page = await openPage("phone", { path: "widgets/p:suggesting" });
const asked = async () => (await page.requestsTo("/api/v2/plugins/", "GET")).filter(request => request.url.includes("/search?"));
const searches = async () => (await asked()).length;
const statusText = () => page.text(".page .status");
const typeText = async text => {
  await page.type(await page.js("document.querySelector('.search input').placeholder"), text);
};
const emptyField = () => page.js("(e => { e.value = ''; e.dispatchEvent(new Event('input', {bubbles: true})); return 1; })(document.querySelector('.search input'))");

await page.press("Hinzufügen");
await check("the search opens with its label as title", () => page.title(), "Quellen");
await check("the suggestions come without a letter typed", () => page.rows(), rows => rows.join("|") === "Nordblatt|Küstenbote|World Courier", { timeout: 8000 });
await check("... no hint stands above them", statusText, null);
await check("each suggestion has its note as second line", async () => [(await page.row("Nordblatt")).subtitle, (await page.row("World Courier")).subtitle].join("|"), "Deutsch, für Deutschland|Englisch");
await check("asked once, with an empty text", async () => (await asked()).map(request => request.url.split("/api/v2/")[1]).join(), "plugins/suggesting/search?key=sources&q=");

await typeText("kü");
await check("typed letters narrow the suggestions", () => page.rows(), rows => rows.join("|") === "Küstenbote", { timeout: 8000 });
await emptyField();
await check("an emptied field brings the suggestions back", () => page.rows(), rows => rows.join("|") === "Nordblatt|Küstenbote|World Courier", { timeout: 8000 });

await page.press("Küstenbote");
await check("a chosen suggestion is added, told in the notice", async () => [await page.title(), await page.notice()].join("|"), "Vorschläge|Küstenbote hinzugefügt.");
await check("... stored without its note", async () => JSON.stringify((await plugin("suggesting")).settings.sources), '[{"value":"coast","label":"Küstenbote"}]');
await check("... the entry is named by its label, its id is not shown", async () => (await page.row("Küstenbote")).subtitle, "");
await page.press("Hinzufügen");
await check("opened again, the chosen one carries the check mark", async () => (await page.row("Küstenbote")).checked, "true", { timeout: 8000 });

await page.load("widgets/p:every");
const before = await searches();
await page.press("Straße");
await check("without browse: the hint, no suggestions", async () => [await statusText(), (await page.rows()).length].join("|"), "Die ersten Buchstaben eintippen.|0");
await ok("... and nothing is asked", (await searches()) === before, (await searches()) - before);
await finish(page);
