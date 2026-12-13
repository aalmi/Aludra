// variants: phone desktop
// "Softwareupdate" below "Allgemein" (docs/updates.md): what the
// page says on the old layout and on the sealed system, the choice of the moment, looking now,
// the automatic updates, the card and the developer option. The service of the test runs the old
// layout: `device.update` is imitated in the page (`window.updateFake`), and the actions are
// answered there and noted in `window.updatePosts`. No question pops up here: only the frame asks.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { openPage, post, VARIANT } from "./lib/page.mjs";

const AFTER = `(path, json) => {
  if (!json || !json.device || !window.updateFake) return undefined;
  json.device.update = Object.assign({}, json.device.update, window.updateFake);
  return json;
}`;
const BEFORE = `(path, method, body) => {
  if (method !== "POST" || !path.includes("/api/v2/update")) return undefined;
  (window.updatePosts = window.updatePosts || []).push(path.replace(/^.*\\/api\\/v2\\//, "") + " " + JSON.stringify(body));
  if (window.updateRefuse) return {status: 422, body: {error: {code: "not_on_power", message: window.updateRefuse, battery_percent: 50}}};
  return {status: 200, body: {ok: true}};
}`;
const SEALED = {
  installable: true, version: "1.3", automatic: "install", channel: "stable", busy: null,
  check: { result: "up_to_date", version: "1.3", security: false, source: "network", at: 1782285000 },
  waiting: null, available: null, last: null, card: null, own: null, question: { version: "1.4", ready: true }, hint: null, channel_shown: false,
};
const page = await openPage(VARIANT, { path: "general/update", fake: { before: BEFORE, after: AFTER } });
let flip = true;
// A change of the real state makes the page ask again and see what is imitated.
const imitate = async update => {
  await page.js(`(window.updateFake = ${JSON.stringify(update)}, 1)`);
  await post("/api/v2/settings", { shuffle: (flip = !flip) });
};
const notes = () => page.texts(".page .note");
const posts = () => page.js("(window.updatePosts || []).join(' | ')");

// ----- the old layout: today's tablets -----
await check("the title", () => page.title(), "Softwareupdate");
await check("the old layout says how it is updated", notes, list => list[0] === "Dieses Gerät wird noch per USB-Stick aktualisiert. Softwareupdates über das WLAN gibt es nach der nächsten Neuinstallation.");
await check("... and offers nothing", () => page.count(".page button.row"), 0);

// ----- the sealed system -----
await imitate(SEALED);
await check("up to date", notes, list => list[0] === "Aludra ist auf dem neuesten Stand.");
await check("the version", () => page.texts(".page .row-name"), list => list.includes("Aludra 1.3"));
await check("no question box on this page, though the frame asks", () => page.count(".dialog"), 0);
await check("the channel is hidden", () => page.count(".page a.row[href$='/channel']"), 0);
await page.pressTwice("Jetzt suchen");
await check("looking now is sent once", posts, 'update {"action":"look"}');

await imitate({ ...SEALED, waiting: { version: "1.4", when: "tonight", tries: 0 } });
await check("an update waits for the night", notes, list => list[0] === "Aludra 1.4 ist geladen. Es wird heute Nacht installiert.");
await check("Heute Nacht carries the check mark", () => page.text(".page [aria-checked=true]"), "Heute Nacht");
await page.press("Später");
await check("later is sent", posts, text => text.endsWith('update {"action":"later"}'));
await page.press("Jetzt");
await check("now asks first", () => page.text(".dialog-title"), "Jetzt installieren?");
await page.press("Abbrechen");
await ok("cancelled: nothing sent", !(await posts()).includes('"now"'));
await page.js("(window.updateRefuse = 'Zum Installieren braucht Aludra das Netzteil und mindestens 50 % Akku. Das Update wird heute Nacht installiert.', 1)");
await page.press("Jetzt");
await page.press("Installieren", { within: ".dialog button" });
await check("without the charger the reason is told", () => page.notice(), text => text.startsWith("Zum Installieren braucht Aludra das Netzteil"));
await page.js("(window.updateRefuse = '', 1)");

await imitate({ ...SEALED, channel_shown: true });
await check("revealed on the frame: the channel shows here too", async () => (await page.row("Kanal")).value, "Stabil");
await imitate({ ...SEALED, waiting: { version: "1.4", when: "later", later_until: 1782892800, tries: 0 } });
await check("later ends after seven days", notes, list => list[0] === "Aludra 1.4 ist geladen. Ohne andere Wahl wird es ab dem 1. Juli 2026 nachts installiert." && list.includes("Bei „Später“ installiert Aludra nach sieben Tagen von selbst in der Nacht."));
await imitate({ ...SEALED, channel: "beta", channel_shown: true, check: { ...SEALED.check, result: "channel_expired" }, own: { source: "https://updates.example.org", keys: 2 } });
await check("a channel past its date", notes, list => list[0].startsWith("Kanal veraltet: ") && list[0].includes("30 Tagen"));
await check("... in the warning colour", () => page.count(".page .note.is-failed"), 1);
await check("the developer option is shown", async () => (await page.row("Eigene Update-Quelle")).value, "https://updates.example.org");
await check("... and with it the channel", async () => (await page.row("Kanal")).value, "Beta");

await imitate({ ...SEALED, card: { file: "aludra-1.4.raucb", version: "1.4", result: "available" }, last: { result: "fell_back", version: "1.4", at: 1782285000 } });
await check("falling back is told", notes, list => list.includes("Das Update auf 1.4 ist fehlgeschlagen. Die vorige Version läuft."));
await check("the bundle on the card", async () => (await page.row("aludra-1.4.raucb")).subtitle, "Version 1.4 · Neuer als die laufende Version");
await page.press("Von der SD-Karte installieren");
await check("the card is sent", posts, text => text.endsWith('update {"action":"card"}'));

await page.press("Automatische Updates");
await check("the modes", () => page.texts(".page [role=radio]"), list => list.join() === "Automatisch,Nur melden,Aus");
await page.press("Nur melden");
await check("a mode is sent", posts, text => text.endsWith('update/settings {"automatic":"notify"}'));
await page.back();
await page.load("general");
await imitate(SEALED);
await check("Allgemein leads here with the version", async () => (await page.row("Softwareupdate")).value, "1.3");
await ok("no error in the page", (await page.pageErrors()).length === 0, await page.pageErrors());
await finish(page);
