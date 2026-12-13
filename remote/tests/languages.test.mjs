// language: ask
// The page speaks the language of the frame (docs/translations.md): asked for
// once at the first start, chosen under Allgemein › Sprache, followed while the page is open,
// German where a language lacks a text, right to left with Arabic digits in Arabic. The service
// ships no other language than German yet: the page gets the small files of
// remote/tests/fixtures/texts (a handful of keys each, no translations) in place of its own.
import { readFileSync } from "node:fs";
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { openPage, post, sleep, state } from "./lib/page.mjs";

const fixture = code => readFileSync(new URL(`fixtures/texts/${code}.json`, import.meta.url), "utf-8");
const FILES = { ar: fixture("ar"), en: fixture("en"), fr: fixture("fr") };
const BEFORE = `(path, method, body) => {
  const files = ${JSON.stringify(FILES)};
  const found = /\\/texts\\/([a-z]+)\\.json$/.exec(path);
  if (found && files[found[1]]) return {body: JSON.parse(files[found[1]])};
  if (method === "POST" && path.endsWith("/api/v2/settings") && window.refuseWith) return window.refuseWith;
  return undefined;
}`;
const root = page => page.js("({lang: document.documentElement.lang, dir: document.documentElement.dir})");
const sidebar = page => page.texts(".sidebar .row .row-name");
const ARABIC_DIGITS = /^[\u0660-\u0669]+$/;
// The texts module of the page, to ask it for a counted text.
const counted = (page, numbers) =>
  page.js(`import(new URL("texts.js", document.querySelector("script[type=module]").src)).then(m => ${JSON.stringify(numbers)}.map(n => m.T.photoCount({count: n})))`);

// ----- the first start: the frame asks for its language, before anything else -----
const page = await openPage("desktop", { fake: { before: BEFORE } });
await check("at the first start the page asks for the language", () => page.text(".dialog-title"), "Sprache wählen");
await check("... every language by its own name", () => page.texts(".dialog-buttons button"), names => names.join("|") === "Deutsch|English|Español|Italiano|Français|العربية");
await check("... each in its own language and direction", () => page.js("[...document.querySelectorAll('.dialog-buttons button')].map(b => b.lang + ':' + b.dir).join(' ')"), "de:ltr en:ltr es:ltr it:ltr fr:ltr ar:rtl");
await page.js("(document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape'})), 1)");
await check("... Escape does not put the question away", () => page.count(".dialog"), 1);
await page.press("English", { within: "button" });
await check("the choice becomes the setting of the frame", async () => (await state()).context.language, "en");
await check("... the frame asks no more", async () => (await state()).language.ask, false);
await check("... and the page speaks English at once", () => root(page), value => value.lang === "en" && value.dir === "ltr");
await check("... the sections in English", () => sidebar(page), names => names.join("|") === "Photos|Slideshow|Display & Brightness|Widgets|Wi-Fi|General");
await check("... the question is gone", () => page.count(".dialog"), 0);

// ----- a text the language lacks is said in German -----
await page.go("general");
await check("a text English lacks is said in German", () => page.rows(), rows => rows.includes("Adresse im WLAN") && rows.includes("Language"));
await check("the row of the language names it in its own words", async () => (await page.row("Language")).value, "English");

// ----- the page of the languages: the choice is posted -----
await page.press("Language", { within: ".row" });
await check("the page of the languages lists them all", () => page.rows(), rows => rows.join("|") === "Deutsch|English|Español|Italiano|Français|العربية");
await check("... with the check mark at the one in use", async () => (await page.row("English")).checked, "true");
await check("... the Arabic name read right to left", () => page.js("[...document.querySelectorAll('.page .row-name [lang=ar]')].map(e => e.dir).join()"), "rtl");
await page.press("Deutsch", { within: ".row" });
await check("choosing posts the setting", () => page.requestsTo("/api/v2/settings", "POST").map(request => request.body), bodies => bodies.includes('{"language":"de"}'), { timeout: 3000 });
await check("... the frame speaks German", async () => (await state()).context.language, "de");
await check("... and so does the page", () => page.title(), "Sprache");
await check("... where it was", () => page.path(), "general/language");

// ----- a change on the frame reaches the page while it is open -----
await post("/api/v2/settings", { language: "ar" });
await check("Arabic, chosen at the frame: the page turns right to left", () => root(page), value => value.lang === "ar" && value.dir === "rtl", { timeout: 8000 });
await check("... in its words", () => sidebar(page), names => names[0] === "الصور" && names[5] === "عام");
await check("... the arrows point the other way", () => page.js("getComputedStyle(document.querySelector('.bar-button svg')).transform"), value => value !== "none");
await page.go("general");
const general = async () => (await page.row("التاريخ والوقت")).value;
await check("a date and a time in Arabic digits", general, value => /[\u0660-\u0669]/.test(value) && !/[0-9]/.test(value) && value.includes("الساعة"));
await check("... the time counted in 24 hours, without ص or م (meta.clock)", general, value => !/(^|\s)[صم](\s|$)/.test(value));
await page.go("photos");
await check("a number in Arabic digits", () => page.js("document.querySelector('.sidebar .row-value').textContent"), value => ARABIC_DIGITS.test(value));
await check("the six forms of Arabic", () => counted(page, [0, 1, 2, 3, 11, 100]), forms => forms.join("|") === "لا صور|صورة واحدة|صورتان|٣ صور|١١ صورة|١٠٠ صورة");
await check("a Latin name in an Arabic sentence stands isolated", () => page.js(`import(new URL("texts.js", document.querySelector("script[type=module]").src)).then(m => m.T.connecting({network: "Beispielnetz"}))`), "جارٍ الاتصال بـ \u2068Beispielnetz\u2069 …");
await ok("the browser keeps the language for the next start", (await page.js("localStorage.getItem('aludra-language')")).includes('"code":"ar"'));

// ----- the plural rules of German and French -----
await post("/api/v2/settings", { language: "fr" });
await check("French: 0 and 1 are one", () => counted(page, [0, 1, 2]), forms => forms.join("|") === "0 photo|1 photo|2 photos", { timeout: 8000 });
await check("... and the page is left to right again", () => root(page), value => value.dir === "ltr");
await post("/api/v2/settings", { language: "de" });
await check("German: 1 is one, 0 is other", () => counted(page, [0, 1, 2]), forms => forms.join("|") === "0 Fotos|1 Foto|2 Fotos", { timeout: 8000 });

// ----- errors are said by their code, never by the note of the service -----
await page.go("slideshow");
await page.js(`(window.refuseWith = {status: 400, body: {error: {code: "invalid_setting", message: "A note for people reading the API", key: "shuffle"}}}, 1)`);
await page.press("Zufällige Reihenfolge", { within: ".row" });
await check("a refusal is said by its code", () => page.notice(), "Die Änderung wurde nicht gespeichert. Diese Angabe passt nicht.", { timeout: 3000 });
await sleep(4200);
await page.js(`(window.refuseWith = {status: 503, body: {error: {code: "something_new", message: "A note"}}}, 1)`);
await page.press("Zufällige Reihenfolge", { within: ".row" });
await check("an unknown code: a general sentence by the status", () => page.notice(), "Die Änderung wurde nicht gespeichert. Im Gerät ist ein Fehler aufgetreten. Bitte noch einmal versuchen.", { timeout: 3000 });
await page.js("(window.refuseWith = null, 1)");

// ----- before it is paired, the page speaks the language of the frame -----
const stranger = await openPage("phone", { fake: { before: BEFORE } });
await stranger.unpair();
await post("/api/v2/settings", { language: "en" });
await stranger.js("(document.dispatchEvent(new Event('visibilitychange')), 1)");
await check("an unpaired page asks for the code in the language of the frame", () => stranger.text(".pairing .large-title"), "Pair with Aludra", { timeout: 8000 });
await post("/api/v2/pairing/cancel", {});
await post("/api/v2/settings", { language: "de" });
await ok("no errors in the pages", page.errors.length + stranger.errors.length === 0, [...page.errors, ...stranger.errors].join(" | "));
await finish(page, stranger);
