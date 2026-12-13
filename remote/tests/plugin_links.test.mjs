// variants: phone desktop
// "Gerade am Rahmen": the links of what a plugin shows (`links` of the plugin in the state), each
// opening on the site of its source without the address of the page. The service lets only https
// through (service/tests/test_plugin_links.py). Here the state is changed in the page, so that
// the page meets entries the test machine has no source for: old, other languages, not https.
import { check, finish } from "../../tests/lib/checks.mjs";
import { openPage, post, VARIANT } from "./lib/page.mjs";

// Puts `window.links` (and `window.linksStatus`) into the plugin `news` of every state.
const AFTER = `(path, json) => {
  const news = json && Array.isArray(json.plugins) ? json.plugins.find(entry => entry.id === "news") : null;
  if (!news || window.links === undefined) return undefined;
  news.links = window.links;
  if (window.linksStatus) news.status = window.linksStatus;
  return json;
}`;
const HOUR = 3600;

await post("/api/v2/plugins/news", { enabled: true });
const page = await openPage(VARIANT, { path: "widgets/p:news", fake: { after: AFTER } });
const now = await page.js("window.aludra.state.time.now");
const link = (number, more = {}) => ({ title: `Meldung ${number}`, source: "tagesschau", url: `https://nachrichten.example/${number}.html`, language: "de", time: now - 600, until: now + HOUR, ...more });

// Shows these links (null: none offered) with this status, at once and in every later state.
async function show(links, status = "") {
  await page.js(`(() => {
    window.links = ${JSON.stringify(links)};
    window.linksStatus = ${JSON.stringify(status)};
    const news = window.aludra.state.plugins.find(entry => entry.id === "news");
    news.links = window.links;
    if (window.linksStatus) news.status = window.linksStatus;
    window.aludra.render();
    return 1;
  })()`);
}
const anchors = () => page.js("[...document.querySelectorAll('.page a.row')].map(a => [a.getAttribute('href'), a.target, a.rel, a.querySelector('.row-name > bdi').lang].join(' ')).join('|')");

// ----- the row on the page of the plugin -----
await show([link(1), link(2, { until: now - 1 }), link(3, { until: null })]);
await check("the page of the plugin has a row with the links still current", async () => (await page.row("Gerade am Rahmen")).value, "2");
await show(null);
await check("... none without links offered (switched off, a source to choose)", async () => (await page.rows()).includes("Gerade am Rahmen"), false);

// ----- the list -----
const arabic = link(4, { title: "عنوان تجريبي", source: "BBC Arabic", language: "ar" });
const yesterday = link(5, { time: now - 26 * HOUR });
const own = link(6, { source: "Stadtblog", time: null });
await show([link(1), link(2, { until: now - 1 }), arabic, yesterday, own]);
await page.press("Gerade am Rahmen");
await check("its page lists the current ones in the order of the plugin", async () => [await page.title(), (await page.rows()).join("|")].join("#"), "Gerade am Rahmen#Meldung 1|عنوان تجريبي|Meldung 5|Meldung 6");
await check("... each opens next to the page, without its address, its headline in its own language", anchors, [1, 4, 5, 6].map(number => `https://nachrichten.example/${number}.html _blank noopener noreferrer ${number === 4 ? "ar" : "de"}`).join("|"));
await check("... the document keeps its address too", () => page.js("document.referrer === '' && fetch('/', {cache: 'no-store'}).then(r => r.headers.get('Referrer-Policy'))"), "no-referrer");
await check("below the headline the source and the time of today", async () => (await page.row("Meldung 1")).subtitle, subtitle => /^tagesschau, \d\d:\d\d Uhr$/.test(subtitle));
await check("... of another day with the day", async () => (await page.row("Meldung 5")).subtitle, subtitle => /^tagesschau, \d\d\.\d\d\.\d{4}, \d\d:\d\d Uhr$/.test(subtitle));
await check("... without a time only the source (an own feed)", async () => (await page.row("Meldung 6")).subtitle, "Stadtblog");
await check("a headline of the other direction stands isolated", () => page.js("[...document.querySelectorAll('.page .row-name > bdi')].some(b => b.textContent === 'عنوان تجريبي')"), true);
await check("the note says where a tap leads", async () => (await page.texts(".page .note")).join("|"), "Ein Tipp öffnet den Beitrag auf der Seite der Quelle.");
await check("nothing is wider than the window", async () => (await page.sideways()).join(), "");

// ----- what the page refuses, and the other states -----
await show([link(1), link(7, { url: "javascript:alert(1)" })]);
await check("an address that is not https gets no link", async () => [(await page.row("Meldung 7")).tag, await page.count(".page a.row")].join(), "div,1");
await show([link(1)], "stale");
await check("after a failed update the last links stay, with a note", async () => (await page.texts(".page .note")).join("|"), "Der letzte Abruf ist gescheitert. Du siehst den letzten Stand.|Ein Tipp öffnet den Beitrag auf der Seite der Quelle.");
await show([link(2, { until: now - 1 })]);
await check("when every link has run out, the page says so", () => page.text(".page .status"), "Gerade zeigt der Rahmen hier nichts, das sich öffnen lässt.");
await show(null);
await check("... as it does when the plugin offers none", () => page.text(".page .status"), "Gerade zeigt der Rahmen hier nichts, das sich öffnen lässt.");
await page.go("widgets/p:news/links");
await check("the page has its own address", () => page.title(), "Gerade am Rahmen");

// ----- in an Arabic frame the line below the headline runs right to left -----
await show([link(1)]);
await post("/api/v2/settings", { language: "ar" });
await page.until("document.documentElement.dir === 'rtl'", { timeout: 10000 });
await check("the Latin name of the source stands isolated in the sentence of the page", () => page.js("(s => [s.firstElementChild.localName, s.textContent.startsWith('\u2068tagesschau\u2069')].join())(document.querySelector('.page .row-subtitle'))"), "span,true");
await post("/api/v2/settings", { language: "de" });
await page.until("document.documentElement.lang === 'de'", { timeout: 10000 });

await page.close();
finish();
