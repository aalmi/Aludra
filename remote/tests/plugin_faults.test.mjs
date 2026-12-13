// The page of a plugin with the status `error`: the reason stands below the main button in
// German, whatever the service wrote as `message`, and the button stays usable, because off and on
// again is the new chance of the plugin (docs/plugins.md). Only a description that is not valid
// locks it. On the test plugins `every` and `broken` (display/tests/plugins).
import { check, finish } from "../../tests/lib/checks.mjs";
import { openPage, plugin, post } from "./lib/page.mjs";

const AGAIN = " Zum erneuten Versuch aus- und wieder einschalten.";
const SUMMARY = "Ein Widget mit jeder Art von Einstellung.";
const BLOCKED = `Dieses Widget hat die Anzeige aufgehalten und wurde abgeschaltet.${AGAIN}`;
const NOT_LOADING = `Die Karte dieses Widgets lässt sich nicht laden.${AGAIN}`;
const NO_DATA_PART = `Der Datenteil dieses Widgets lässt sich nicht laden.${AGAIN}`;
const NOT_VALID = "Die Beschreibung dieses Widgets ist ungültig. Es lässt sich nicht einschalten.";
// A data part that does not load, imitated (no test plugin has one): while the plugin is on,
// until the test lets it load.
const DATA_FAULT = `(path, json) => {
  const entry = json && Array.isArray(json.plugins) && json.plugins.find(found => found.id === "every");
  if (!entry || !entry.enabled || window.dataPartLoads) return undefined;
  Object.assign(entry, {status: "error", fault: "data", message: "SyntaxError: '(' was never closed", data: null});
  return json;
}`;

await post("/api/v2/plugins/every", { enabled: true });
await post("/api/v2/display", { failed: { plugin: "every", reason: "blocked" } });
const page = await openPage("phone", { path: "widgets/p:every" });
// The main button (locked, its text) and the sentence below it: the reason, shown as a failure,
// or else the summary.
const shown = () => page.js("((b, failed) => b && [b.disabled, b.textContent, (failed || document.querySelector('.widget-summary')).textContent, Boolean(failed)].join('|'))(document.querySelector('.page .primary'), document.querySelector('.page .note.is-failed'))");
const held = async () => (entry => [entry.enabled, entry.status === "error", entry.fault, entry.display_failure].join("|"))(await plugin("every"));
const flip = () => page.pressSelector(".page .primary");

// ----- a display part the display switched off -----
await check("the frame names the part at fault", held, "true|true|display|blocked");
await check("a card that blocked the display: the reason in German, the button not locked", shown, `false|Entfernen|${BLOCKED}|true`);
await flip();
await check("switched off in the frame, and the fault is forgotten", held, "false|false||");
await check("... the page shows the summary again", shown, `false|Hinzufügen|${SUMMARY}|false`);
await flip();
await check("switched on again: the new chance", held, "true|false||");
await check("... and nothing is said of a fault", shown, `false|Entfernen|${SUMMARY}|false`);
await post("/api/v2/display", { failed: { plugin: "every", reason: "load" } });
await check("a card that does not load: its own sentence, without a reload", shown, `false|Entfernen|${NOT_LOADING}|true`);
await post("/api/v2/plugins/every", { enabled: false });
await post("/api/v2/plugins/every", { enabled: true });

// ----- a data part that does not load -----
await page.fake({ after: DATA_FAULT });
await page.load("widgets/p:every");
await check("a data part that does not load: the reason in German, the button not locked", shown, `false|Entfernen|${NO_DATA_PART}|true`);
await flip();
await check("it can be switched off", async () => (await plugin("every")).enabled, false);
await check("... and the page follows", shown, `false|Hinzufügen|${SUMMARY}|false`);
await page.js("(window.dataPartLoads = true, 1)");
await flip();
await check("and on again", async () => (await plugin("every")).enabled, true);
await check("... loading by now, it is a plugin like any other", shown, `false|Entfernen|${SUMMARY}|false`);

// ----- a description that is not valid -----
await page.fake(null);
await page.load("widgets/p:broken");
await check("the frame names the description", async () => (await plugin("broken")).fault, "description");
await check("Hinzufügen is locked and the sentence says why", shown, `true|Hinzufügen|${NOT_VALID}|true`);

await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
