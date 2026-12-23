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

// An address that is a secret (`secret`): stored, it comes back only as a handle.
const SECRET = "https://cal.example.org/token-4711/basic.ics";
const hidden = async () => (await plugin("feeding")).settings.private;
const addressField = () => page.js("(f => [f.value, f.placeholder].join('|'))(document.querySelector('.page input'))");
await page.load("widgets/p:feeding/s:private:new");
await page.type("Private Adresse", SECRET);
await page.press("Hinzufügen");
await check("a secret address is stored and comes back as a handle", async () => (await hidden()).map(entry => entry.address.slice(0, 5)).join(), "kept:", { timeout: 8000 });
const handle = (await hidden())[0].address;
await ok("... the state never holds it", !JSON.stringify(await plugin("feeding")).includes("token-4711"));
await page.load("widgets/p:feeding/s:private:0");
await check("its page says that one is stored and does not show it", addressField, "|Gespeichert");
await check("... and how to change it", async () => (await page.texts(".page .note")).join("|"), notes => notes.includes("Zum Ändern einen neuen eintragen."));
await page.type("Name", "Familie");
await page.press("Sichern");
await check("renamed without typing it again, the address stays", async () => JSON.stringify(await hidden()), JSON.stringify([{ address: handle, name: "Familie" }]), { timeout: 8000 });
await page.load("widgets/p:feeding/s:private:0");
await page.type("Gespeichert", "x");
await page.type("Gespeichert", "");
await page.press("Sichern");
await check("typed and cleared again, the stored one stays", async () => [await page.title(), (await hidden())[0].address === handle].join("|"), "Eigene Feeds|true", { timeout: 8000 });
await page.load("widgets/p:feeding/s:private:0");
await page.type("Gespeichert", "https://cal.example.org/other/basic.ics");
await page.press("Sichern");
await check("another address replaces it", async () => (await hidden()).map(entry => entry.address !== handle && entry.address.startsWith("kept:")).join(), "true", { timeout: 8000 });

// While the frame fetches an address, another device moves the entries: nothing gets lost.
const [first] = await hidden();
await post("/api/v2/plugins/feeding", { settings: { private: [first, { address: "https://cal.example.org/langsam.ics", name: "Zweiter" }] } });
await page.load("widgets/p:feeding/s:private:0");
await page.type("Gespeichert", "https://cal.example.org/langsam-neu.ics");
await page.press("Sichern");
await check("the frame is fetching", async () => (await page.texts(".page .note")).join("|"), notes => notes.includes("wird geprüft"));
await post("/api/v2/plugins/feeding", { settings: { private: [(await hidden())[1], first] } });
await check("the entry moved meanwhile, the other one is still there", async () => (await hidden()).map(entry => [entry.name, entry.address === first.address].join()).join("|"), "Zweiter,false|Familie,false", { timeout: 12000 });

// While the frame fetches the address of one entry, the page of another one is opened.
const [second, family] = await hidden();
await page.load("widgets/p:feeding/s:private:1");
await page.type("Gespeichert", "https://cal.example.org/langsam-drei.ics");
await page.press("Sichern");
await check("the frame is fetching again", async () => (await page.texts(".page .note")).join("|"), notes => notes.includes("wird geprüft"));
await page.go("widgets/p:feeding/s:private:0");
await check("the change reaches its own entry, not the one that is open", async () => (await hidden()).map(entry => [entry.name, entry.address === second.address, entry.address === family.address].join()).join("|"), "Zweiter,true,false|Familie,false,false", { timeout: 12000 });

await post("/api/v2/settings", { language: "it" });
await page.load("widgets/p:feeding/s:feeds:new");
await check("... in Italian, Italiano", async () => [(await page.row("Italiano")).checked, (await page.row("Deutsch")).checked].join(), "true,false", { timeout: 8000 });
await finish(page);
