// variants: phone desktop
// The search of "Widgets": it filters while typing, over name, summary,
// category and tag, small and capital letters alike, without accents and Arabic vowel signs, a
// part of a word is enough. Hits in "Andere Länder" are named by the head of the group, which
// opens for every new search and folds again when the text is emptied, unless the user opened
// it. The field keeps focus and caret while the list below it changes.
import { check, finish } from "../../tests/lib/checks.mjs";
import { openPage, post, VARIANT } from "./lib/page.mjs";

const page = await openPage(VARIANT, { path: "widgets" });
const FIELD = "Widgets durchsuchen";
const listed = () => page.js("[...document.querySelectorAll('.page .widget-row .row-name')].map(e => e.firstChild.textContent).join('|')");
const fold = () => page.js("(b => b ? [b.getAttribute('aria-expanded'), b.textContent].join('|') : null)(document.querySelector('.page .fold'))");
const spoken = () => page.text(".page [aria-live]");
const arrangement = () => page.js("[...document.querySelectorAll('.page h2')].some(h => h.textContent === 'Anordnung')");
// Types `text` after what stands in the field, as a keyboard does (the helper replaces it).
const typeOn = async text => {
  await page.send("Input.insertText", { text });
  await page.until("true");
};

await check("the field is a search field with a name, and nothing has the focus at first", () => page.js("(f => [f.type, f.getAttribute('aria-label'), f.placeholder, document.activeElement === f].join('|'))(document.querySelector('.page .search input'))"), `search|${FIELD}|Name, Thema oder Land|false`);
await page.type(FIELD, "Wet");
await check("a part of a word, in any case: the weather and its whole category", listed, text => text.split("|").includes("Wetter") && text.split("|").includes("Regenradar"));
await check("... Anordnung is not to be seen while searching", arrangement, false);
await check("... the number of hits is announced", spoken, text => /^\d+ Treffer$/.test(text));
await typeOn("t");
await check("focus and caret stay in the field while the list changes", () => page.js("(f => [document.activeElement === f, f.value, f.selectionStart].join('|'))(document.querySelector('.page .search input'))"), "true|Wett|4");

await page.type(FIELD, "gaste");
await check("accents count for nothing", listed, "Gästemodus");
await page.type(FIELD, "börsen");
await check("the tag is searched too", listed, "Aktien");

const normalized = text => page.js(`import(new URL("widget_filter.js", document.querySelector("script[type=module]").src)).then(module => module.normalized(${JSON.stringify(text)}))`);
await check("the comparison: small letters, no accents, no Arabic vowel signs or stretching", async () => [await normalized("Crème BRÛLÉE"), await normalized("الطَّقْس"), await normalized("مـرحـبـا")].join("|"), "creme brulee|الطقس|مرحبا");

// Hits in "Andere Länder".
await page.type(FIELD, "frank");
await check("only hits in other countries: the head names them and the group shows them", async () => [await fold(), await listed()].join("#"), "true|1 in anderen Ländern#Anderswo");
await page.type(FIELD, "");
await check("emptied: the group folds again, Anordnung is back", async () => [await fold(), await arrangement()].join("#"), "false|Andere Länder2#true");
await page.pressSelector(".page .fold");
await page.type(FIELD, "weit weg");
await check("opened by the user, the group shows only the hits of a search", async () => [await fold(), await listed()].join("#"), "true|1 in anderen Ländern#Weit weg");
await page.type(FIELD, "");
await check("... and stays open when the text is emptied", fold, "true|Andere Länder2");
await page.pressSelector(".page .fold");
await page.type(FIELD, "frank");
await check("folded by the user at rest, a new search still opens the group for its hits", async () => [await fold(), await listed()].join("#"), "true|1 in anderen Ländern#Anderswo");
await page.type(FIELD, "");
await check("... and emptied, the group stands folded as the user left it", fold, "false|Andere Länder2");

// Nothing found.
await page.type(FIELD, "xyzzy");
await check("no hit anywhere: Nichts gefunden with Filter zurücksetzen", () => page.js("[document.querySelector('.page .status').textContent, document.querySelector('.page .status-action button').textContent, document.querySelectorAll('.page .widget-row').length].join('|')"), "Nichts gefunden|Filter zurücksetzen|0");
await check("... announced as no hits", spoken, "0 Treffer");
await page.press("Filter zurücksetzen");
await check("... which empties the field and gives it the focus", () => page.js("(f => [f.value, document.activeElement === f].join())(document.querySelector('.page .search input'))"), ",true");

// Arabic: right to left, and the vowel signs count for nothing.
await post("/api/v2/settings", { language: "ar" });
await page.until("document.documentElement.dir === 'rtl'", { timeout: 10000 });
await page.type("البحث في الأدوات", "الضيوف");
const plain = await listed();
await page.type("البحث في الأدوات", "الضُّيُوف");
await check("Arabic: typed with vowel signs, the same hits as without them", listed, text => text === plain && text.includes("وضع الضيوف"));
await check("... the page runs right to left: the pill stands left of the name", () => page.js("(r => r.querySelector('.pill').getBoundingClientRect().right <= r.querySelector('.row-name').getBoundingClientRect().left)(document.querySelector('.page .widget-row'))"), true);
await post("/api/v2/settings", { language: "de" });

await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
