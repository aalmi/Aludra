// variants: phone desktop
// A list whose entries are checked before they are stored (`check`, the own feeds of the news):
// the test plugin `feeding` (display/tests/plugins/feeding, shared with the tests of the tablet)
// fetches nothing and answers as the news would. The address is refused by the service
// (not https, not allowed) or by the plugin (no feed), and the reason stands below the fields.
// A good one is stored as the frame checked it, with the name of the feed.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { openPage, plugin, post, VARIANT } from "./lib/page.mjs";

const PLACEHOLDER = "Adresse des Feeds";
await post("/api/v2/plugins/feeding", { enabled: true });
const page = await openPage(VARIANT, { path: "widgets/p:feeding" });
const feeds = async () => (await plugin("feeding")).settings.feeds;
const failure = () => page.text(".page .note.is-failed");
const checks = () => page.requestsTo("/api/v2/plugins/feeding/check", "POST").length;
const add = () => page.pressSelector('.page a[href$="feeds%3Anew"]');
const attempt = async address => {
  await page.type(PLACEHOLDER, address);
  await page.press("Hinzufügen");
};

await add();
const field = await page.js("(f => [f.type, f.inputMode, f.maxLength, f.autocapitalize].join())(document.querySelector('.page input'))");
await ok("the address field brings the keyboard for addresses and takes 500 signs", field === "url,url,500,none", field);
await check("the hint says that the frame fetches the address itself", async () => (await page.texts(".page .note")).join("|"), notes => notes.includes("Aludra ruft diese Adresse selbst ab."));

await attempt("http://blog.example.org/feed");
await check("not https: the service refuses, the page stays", async () => [await failure(), await page.title(), JSON.stringify(await feeds())].join("|"), "Die Adresse muss mit https:// beginnen.|Neuer Eintrag|[]");
await attempt("https://192.168.178.1/feed");
await check("an address of the home network is not allowed", failure, "Diese Adresse darf Aludra nicht abrufen.");
await attempt("https://blog.example.org/kein-feed");
await check("no feed there: the sentence of the plugin", failure, "Unter dieser Adresse liegt kein Feed (RSS oder Atom).");
await ok("... nothing was stored", (await feeds()).length === 0, JSON.stringify(await feeds()));

await page.type(PLACEHOLDER, "blog.example.org/langsam");
await page.press("Hinzufügen");
await check("while the frame fetches the address, the page says so", async () => (await page.texts(".page .note")).join("|"), text => text.includes("Die Adresse wird geprüft …"), { timeout: 2500 });
await check("stored as the frame checked it: https added, the name of the feed", async () => JSON.stringify(await feeds()), JSON.stringify([{ address: "https://blog.example.org/langsam", name: "Mein Feed", language: "de" }]), { timeout: 8000 });
await check("... told in the notice", () => page.notice(), "Mein Feed hinzugefügt.");

const before = checks();
await page.press("Mein Feed");
await page.press("Sichern");
await check("an entry saved unchanged is not fetched again", async () => [await page.title(), checks() - before].join("|"), "Eigene Feeds|0", { timeout: 4000 });
await page.load("widgets/p:feeding/s:feeds:new");
await attempt("https://blog.example.org/langsam");
await check("the same address a second time: not stored twice", async () => [await failure(), (await feeds()).length].join("|"), "Diese Adresse steht schon in der Liste.|1", { timeout: 8000 });
await page.load("widgets/p:feeding/s:feeds:new");
await check("a new entry starts with the language of the frame", async () => (await page.row("Deutsch")).checked, "true");

await post("/api/v2/settings", { language: "it" });
await page.load("widgets/p:feeding/s:feeds:new");
await check("... in Italian, Italiano", async () => [(await page.row("Italiano")).checked, (await page.row("Deutsch")).checked].join(), "true,false", { timeout: 8000 });
await finish(page);
