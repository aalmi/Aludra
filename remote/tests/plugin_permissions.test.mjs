// variants: phone desktop
// What a plugin declares beyond its settings (docs/plugins.md), on the
// test plugin `declared` (display/tests/plugins/declared, shared with the tests of the tablet):
// what the user allows it, a secret it makes visible, content that stays on the frame and the
// works of others it contains.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { openPage, plugin, post, VARIANT } from "./lib/page.mjs";

const TITLES = ["Fotoliste lesen", "Gezeigtes Foto kennen", "Sich melden", "Fotos für die Diashow vorschlagen"];
const SENTENCES = [
  "Aufnahmezeit, Ort und Koordinaten aller Fotos, keine Bilder.",
  "Ort, Koordinaten und Farben des Fotos, das gerade zu sehen ist.",
  "Die Karte kommt nach vorn, wenn sie etwas Dringendes hat.",
  "Vorgeschlagene Fotos kommen häufiger, mit einer Zeile darüber.",
];
const SUMMARY = "Ein Widget, das alles nutzt, was der Benutzer freigeben kann.";
const LOCAL_ONLY = "Was dieses Widget zeigt, ist nur am Gerät selbst zu sehen.";
const REVEALED = "Dieser Wert wird im Widget sichtbar: für alle, die das Gerät sehen.";
const HEADING = "Dieses Widget darf";
const PLACE_HINT = "Der Ort gilt für alle Widgets, die einen brauchen.";

const page = await openPage(VARIANT, { path: "widgets/p:declared" });
// What the frame holds, in the order of the page (the state lists them as the plugin does).
const allow = async () => (held => TITLES.map((title, index) => held[["photos", "current_photo", "attention", "slideshow"][index]]).join())((await plugin("declared")).allow);
// The summary of the plugin and the notes, in the order of the page.
const notes = async () => (await page.texts(".page .widget-summary, .page .note")).join("|");
const headings = async () => (await page.texts(".page .heading")).join("|");
const switches = async () => (await Promise.all(TITLES.map(title => page.row(title)))).map(row => row.checked).join();
const sent = () => page.requestsTo("/api/v2/plugins/declared", "POST").map(request => request.body);
// The sentence that follows the group of the setting with this label.
const below = label => page.js(`(g => g && g.nextElementSibling.textContent)([...document.querySelectorAll(".page .group")].find(g => g.querySelector(".row-name").firstChild.textContent === ${JSON.stringify(label)}))`);
const back = () => page.pressSelector(".bar-button");

// ----- switched off -----
await check("the state of a plugin of the user: the photos are not given until the user decides", allow, "false,false,true,true");
await check("switched off: only where it runs, no other heading", async () => [(await page.rows()).join("|"), await headings()].join("#"), "Länder|Dein Rahmen#Wo es läuft");
await check("... below it the summary and that its content stays on the frame", notes, [SUMMARY, LOCAL_ONLY].join("|"));
await check("the works are named in plain text, not as links", () => page.count(".page .note a"), 0);

// ----- what the user allows -----
await page.press("Hinzufügen");
await check("switched on: a switch per permission in the order of the page, after the place of the frame and before the settings", async () => (await page.rows()).join("|"), ["Länder", "Dein Rahmen", "Ort", ...TITLES, "Passwort", "Zugangsschlüssel"].join("|"));
await check("... under their heading", headings, `Wo es läuft|${HEADING}`);
await check("the frame has switched the plugin on and lists what it asks for, in its own order", async () => (entry => [entry.enabled, Object.keys(entry.allow).join()].join("|"))(await plugin("declared")), "true|slideshow,attention,current_photo,photos");
await check("each says in a second line what it means", async () => (await Promise.all(TITLES.map(title => page.row(title)))).map(row => row.subtitle).join("|"), SENTENCES.join("|"));
await check("the switches stand as the state says", switches, "false,false,true,true");
await check("the second line is smaller and quieter than the name, the switch stands in the middle of the row", () => page.js(`(row => {
  const name = getComputedStyle(row.querySelector(".row-name")), line = getComputedStyle(row.querySelector(".row-subtitle"));
  const box = row.getBoundingClientRect(), knob = row.querySelector(".switch").getBoundingClientRect(), text = row.querySelector(".row-name").getBoundingClientRect();
  return [parseFloat(line.fontSize) < parseFloat(name.fontSize), line.color !== name.color, Math.abs(box.top + box.bottom - knob.top - knob.bottom) <= 1, text.right <= knob.left].join();
})([...document.querySelectorAll(".page [role=switch]")][3])`), "true,true,true,true");
await check("nothing is wider than the window", () => page.sideways(), list => list.length === 0);

const before = sent().length;
await page.press("Fotoliste lesen");
await check("a switch is on at once", async () => (await page.row("Fotoliste lesen")).checked, "true");
await check("... and the frame holds the permission", allow, "true,false,true,true");
await ok("... sent as `allow` with that name alone", sent().slice(before).join() === '{"allow":{"photos":true}}', sent().slice(before).join());
// The moment is made long: on a busy machine two presses of the test take longer than the 350 ms of the page.
await page.timing({ saveDelay: 3000 });
await page.press("Sich melden", { after: 0 });
await page.press("Gezeigtes Foto kennen");
await check("two changes of the same moment arrive", allow, "true,true,false,true", { timeout: 15000 });
await ok("... in a single request", sent().slice(before + 1).join() === '{"allow":{"attention":false,"current_photo":true}}', sent().slice(before + 1).join());
await page.timing({ saveDelay: 350 });
await check("the switches follow", switches, "true,true,false,true");
await post("/api/v2/plugins/declared", { allow: { slideshow: false } });
await check("a change from elsewhere shows without a reload", switches, "true,true,false,false");

// ----- a secret the widget makes visible -----
await check("content that stays on the frame: said below the summary, also while the plugin is on", async () => (await notes()).startsWith(`${SUMMARY}|${LOCAL_ONLY}|`), true);
await check("a secret that becomes visible in the widget says so below its row", () => below("Passwort"), REVEALED);
await check("... a secret that stays hidden does not: the sentence stands once, nothing follows the last setting", notes, [SUMMARY, LOCAL_ONLY, PLACE_HINT, REVEALED].join("|"));
await page.press("Passwort");
await check("the page with the field of that secret says it too", async () => [await page.title(), await notes()].join("#"), `Passwort#${REVEALED}`);
await back();
await page.press("Zugangsschlüssel");
await check("the page of the hidden secret does not", async () => [await page.title(), await notes()].join("#"), "Zugangsschlüssel#");
await back();

// ----- a change the frame refuses is taken back and told -----
const REFUSING = `(path, method) => (method === "POST" && path.endsWith("/api/v2/plugins/declared")
  ? {status: 400, body: {error: {code: "invalid_setting", message: "Diese Angabe passt nicht. (allow)"}}} : undefined)`;
await page.fake({ before: REFUSING });
await page.load("widgets/p:declared");
await page.press("Sich melden");
await check("a refused permission shows at once", async () => (await page.row("Sich melden")).checked, "true");
await check("the refusal is told with its reason", () => page.notice(), "Die Änderung wurde nicht gespeichert. Diese Angabe passt nicht.");
await check("... and the switch is back where the frame has it", switches, "true,true,false,false");
await page.fake(null);
await page.load("widgets/p:declared");

// ----- switched off again, and a plugin that asks for nothing -----
await page.press("Entfernen");
await check("switched off: the permissions are gone from the page", async () => [(await page.rows()).join("|"), await headings()].join("#"), "Länder|Dein Rahmen#Wo es läuft");
await check("... and kept by the frame", allow, "true,true,false,false");
await post("/api/v2/plugins/every", { enabled: true });
await page.load("widgets/p:every");
await check("a plugin without permissions: its settings, but no such group", async () => [(await page.rows()).includes("Leitspruch"), (await headings()).includes(HEADING), (await page.rows()).some(row => TITLES.includes(row))].join(), "true,false,false");
await check("... nothing about content that stays on the frame or a visible secret", async () => (found => [LOCAL_ONLY, REVEALED].map(text => found.includes(text)).join())(await notes()), "false,false");

await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
