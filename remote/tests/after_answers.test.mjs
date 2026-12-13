// variants: phone
// What the page does once an answer comes, and what it must not do meanwhile: a page that saved
// leads back only if the user is still on it, the clock shows the time just set, and a new
// version of the page is not loaded over a change on its way or a text not saved yet.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { openPage, post, sleep } from "./lib/page.mjs";

// Holds a request back while its flag is set in the page (`window.hold.<name>`), until
// `window.release.<name>()`. Answers "/" with another version of the page once `window.updated`.
const BEFORE = `async (path, method) => {
  const name = method === "POST" && path.endsWith("/api/v2/plugins/every") ? "plugin" : method === "POST" && path.endsWith("/api/v2/settings") ? "settings" : "";
  window.hold = window.hold || {};
  window.release = window.release || {};
  if (name && window.hold[name]) await new Promise(resolve => (window.release[name] = resolve));
  if (path === "/" && window.updated) return {body: "<script type=module src=/remote/0123456789ab/js/main.js></script>"};
  return undefined;
}`;
await post("/api/v2/plugins/every", { enabled: true });
const page = await openPage("phone", { path: "widgets/p:every", fake: { before: BEFORE } });

// ----- Sichern, then elsewhere before the answer -----
await page.press("Leitspruch");
await page.js("(window.hold.plugin = true, 1)");
await page.type("Leitspruch", "Guten Tag");
await page.press("Sichern");
await page.go("general");
await page.js("(window.release.plugin(), window.hold.plugin = false, 1)");
await sleep(500);
await check("the answer comes after the user went elsewhere: the user stays there", () => page.path(), "general");
await page.go("widgets/p:every");
await page.press("Leitspruch");
await page.type("Leitspruch", "Hallo Welt");
await page.press("Sichern");
await check("... and still on the page, it leads back as before", () => page.path(), "widgets/p:every");

// ----- a text saved on its own page goes after a change of the same plugin made before -----
const pluginPosts = async () => (await page.requestsTo("/api/v2/plugins/every", "POST")).map(request => request.body);
const before = (await pluginPosts()).length;
await page.press("Leitspruch");
await page.type("Leitspruch", "Der Reihe nach");
// The switch waits a moment before it is sent. "Sichern" comes within that moment.
await page.js("(window.aludra.edits.enablePlugin('every', true), 1)");
await page.press("Sichern");
await check("the change made first is sent first", async () => (await pluginPosts()).slice(before), posts => posts.length === 2 && posts[0].includes("enabled") && posts[1].includes("Der Reihe nach"));
await check("... and the page leads back", () => page.path(), "widgets/p:every");

// ----- the clock just set is asked for as a whole: its time is not in the revision -----
await page.go("general/date-time");
await page.press("Übernehmen");
await check("set: back to Allgemein", () => page.title(), "Allgemein");
const sent = page.requests.findIndex(request => request.url.endsWith("/api/v2/clock") && request.method === "POST");
const asked = page.requests.slice(sent + 1).filter(request => /\/api\/v2\/state(\?|$)/.test(request.url));
await ok("after setting, the state is asked for without since", asked.some(request => !request.url.includes("since=")), asked.map(request => request.url));

// ----- an address with a word every object knows is no region of time zones -----
await page.go("general/date-time/time-zone/constructor");
await check("constructor: the list of regions", () => page.title(), "Zeitzone");

// ----- another version of the page: not loaded over unsaved work -----
const reloaded = () => page.js("!window.updated && Boolean(window.aludra && window.aludra.state)");
const showAgain = () => page.js("(document.dispatchEvent(new Event('visibilitychange')), 1)");
await page.go("widgets/p:every");
await page.press("Leitspruch");
await page.type("Leitspruch", "nicht gesichert");
await page.js("(document.activeElement.blur(), window.updated = true, 1)");
await showAgain();
await sleep(800);
await ok("a text typed and not saved, the keyboard gone: the page stays", !(await reloaded()));
await page.go("widgets/p:every");
await check("... and is loaded anew once the user leaves the field's page", reloaded, true, { timeout: 5000 });

await page.js("(window.hold.settings = true, window.aludra.edits.change({shuffle: true}, true), window.updated = true, 1)");
await showAgain();
await sleep(800);
await ok("a change on its way: the page stays", !(await reloaded()));
await page.js("(window.release.settings(), window.hold.settings = false, 1)");
await check("... and is loaded anew once it is answered", reloaded, true, { timeout: 5000 });

await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
