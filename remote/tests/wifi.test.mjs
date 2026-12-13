// variants: phone desktop
// Section "WLAN" and its page "Bekannte Netze". The test
// machine has no Wi-Fi the frame could use, so the answers about it are imitated in the page as
// the service gives them: the frame is in "Beispielnetz", the one network it knows, sees four
// other networks, and gets into a network with the password "richtig-123" or without one. A
// network it got into becomes known and can be joined again without a password. Everything
// else goes to the real service. A search waits while window.wifiFake.hold is set (at first it
// is), so that the test sees the page while the frame searches, however fast the machine is.
// Credentials are on their way while window.wifiFake.holdJoin is set, for the same reason.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { openPage, post, VARIANT } from "./lib/page.mjs";

const NETWORKS = [
  { ssid: "Beispielnetz", signal: 71, secured: true },
  { ssid: "Gastnetz", signal: 95, secured: true },
  { ssid: "Werkstatt", signal: 70, secured: true },
  { ssid: "Leseecke", signal: 50, secured: false },
  { ssid: "Gartenhaus", signal: 20, secured: true },
];
const BEFORE = `async (path, method, body) => {
  const fake = window.wifiFake || (window.wifiFake = {ssid: "Beispielnetz", connected: true, known: ["Beispielnetz"], scans: 0, mode: "all", hold: true});
  const later = answer => new Promise(resolve => setTimeout(() => resolve(answer), 300));
  const released = (flag = "hold") => new Promise(resolve => { const look = () => (fake[flag] ? setTimeout(look, 20) : resolve()); look(); });
  const join = ssid => Object.assign(fake, {ssid, connected: true, known: [ssid, ...fake.known.filter(name => name !== ssid)], stale: true});
  // The frame went into a network this computer is not in: it no longer answers here.
  if (fake.gone && path.endsWith("/api/v2/state")) throw new TypeError("Failed to fetch");
  if (path.endsWith("/api/v2/wifi/networks")) {
    fake.scans += 1;
    await released();
    if (fake.mode === "down") return later({status: 500, body: {}});
    const found = fake.mode === "none" ? [] : fake.mode === "own" ? ${JSON.stringify(NETWORKS.slice(0, 1))} : ${JSON.stringify(NETWORKS)};
    return later({body: {networks: found.map(network => ({...network, known: fake.known.includes(network.ssid)}))}});
  }
  if (path.endsWith("/api/v2/wifi") && method === "POST") {
    fake.sent = body;
    await released("holdJoin");
    if (body.password === "anderes-netz-123") return (fake.gone = true, later({body: {ok: true}}));
    // A known network without a password: the service of the test machine knows none.
    if (body.password === null && fake.known.includes(body.ssid)) return (join(body.ssid), later({body: {ok: true}}));
    // New credentials: the service checks them. A wrong password changes nothing.
    if (body.password === "" || body.password === "richtig-123") join(body.ssid);
    return undefined;
  }
  if (path.endsWith("/api/v2/wifi/forget")) {
    const known = fake.known.filter(name => name !== body.ssid);
    // Forgotten the network in use: the frame takes the next known one.
    const next = body.ssid === fake.ssid ? {ssid: known[0] || null, connected: known.length > 0} : {};
    Object.assign(fake, {known, forgotten: body.ssid, stale: true}, next);
    return later({body: {ok: true}});
  }
  // After a change of the imitated Wi-Fi the next question for the state gets the whole state,
  // as if the service had changed it.
  if (path.endsWith("/api/v2/state") && fake.stale) {
    fake.stale = false;
    return {body: await (await fetch("/api/v2/state")).json()};
  }
  return undefined;
}`;
const AFTER = `(path, json) => {
  const fake = window.wifiFake || {ssid: "Beispielnetz", connected: true, known: ["Beispielnetz"]};
  if (!json || !json.device) return undefined;
  const secured = ssid => ssid !== "Leseecke";
  const known = fake.known.map((ssid, index) => ({ssid, secured: secured(ssid), hidden: false, last_connected: 1795600000 - index, current: fake.connected && fake.ssid === ssid}));
  json.device.wifi = {present: true, connected: fake.connected, ssid: fake.ssid, signal: fake.connected ? 71 : null, address: fake.connected ? "192.168.0.42" : null, known};
  return json;
}`;
// The service of the test machine never gets into a network, so it remembers none: the imitation does.
const stored = () => page.js("window.wifiFake.ssid");

// ----- a frame without a Wi-Fi adapter (the test machine as it is) -----
const page = await openPage(VARIANT, { path: "wifi" });
await check("no adapter: the page says so and offers nothing", async () => [await page.text(".page .status"), (await page.rows()).length].join("|"), "In diesem Gerät wurde kein WLAN-Adapter gefunden.|0");
await ok("... and the service was not asked to search", page.requestsTo("/api/v2/wifi/networks").length === 0);

// ----- the frame in its network -----
await page.fake({ before: BEFORE, after: AFTER });
await page.load("wifi");
await check("while the frame searches a waiting sign stands next to the heading", () => page.js("Boolean(document.querySelector('.page .heading .spinner'))"), true);
await page.js("window.wifiFake.hold = false");
await check("the network of the frame stands on top with check mark and signal", () => page.js("(r => [r.querySelector('.row-name').textContent, r.classList.contains('is-checked'), r.querySelector('.signal').getAttribute('aria-label'), r.querySelectorAll('.signal .is-on').length].join('|'))(document.querySelector('.page .group .row'))"), "Beispielnetz|true|Signalstärke 3 von 4|3");
await check("the networks in reach, strongest first, without the frame's own", () => page.js("[...document.querySelectorAll('.page .group')[1].querySelectorAll('.row')].map(r => r.querySelector('.row-name').textContent + ':' + (r.querySelector('.lock') ? 'lock' : r.querySelector('.row-value').textContent) + ':' + r.querySelectorAll('.signal .is-on').length).join()"), "Gastnetz:lock:4,Werkstatt:lock:3,Leseecke:Offen:2,Gartenhaus:lock:1");
await check("the network of the frame is named for screen readers, as a group (a name on a plain div is left out)", () => page.js("(r => r.getAttribute('role') + '|' + r.getAttribute('aria-label'))(document.querySelector('.page .group .row'))"), "group|Beispielnetz, verbunden");
await check("no name for screen readers on an element without a role", () => page.count("div[aria-label]:not([role]), span[aria-label]:not([role]), p[aria-label]:not([role])"), 0);
await check("screen readers hear whether a network is secured", () => page.js("[...document.querySelectorAll('.page .group')[1].querySelectorAll('.row')].map(r => r.getAttribute('aria-label')).slice(0, 3).join('|')"), "Gastnetz, gesichert|Werkstatt, gesichert|Leseecke, offen");
await check("below: search again, the known networks, forget", () => page.rows(), rows => rows.slice(-3).join("|") === "Erneut suchen|Bekannte Netze|Dieses WLAN vergessen");
await check("... the known networks with their number", async () => (await page.row("Bekannte Netze")).value, "1");
await check("the waiting sign is gone after the search", () => page.count(".page .heading .spinner"), 0);
if (VARIANT === "desktop") await check("the list of the sections names the network", async () => page.text(".sidebar [aria-current=page] .row-value"), "Beispielnetz");
await page.js("window.wifiFake.hold = true");
await page.press("Erneut suchen");
await check("Erneut suchen searches again and is pale meanwhile", async () => [await page.js("window.wifiFake.scans"), (await page.row("Erneut suchen")).off].join(), "2,true");
await page.js("window.wifiFake.hold = false");
await check("... until the answer is there", async () => (await page.row("Erneut suchen")).off, false);

// A secured network: the page for the password.
await page.press("Gastnetz, gesichert");
await check("a secured network leads to a page with its name", async () => [await page.title(), await page.path(), await page.js("(i => i.type + ':' + i.maxLength)(document.querySelector('.page input'))")].join("|"), "Gastnetz|wifi/n:Gastnetz|password:63");
await page.type("Passwort", "kurz");
await page.press("Verbinden");
await check("a password the frame refuses: its sentence in the warning colour, the button works again", async () => [await page.text(".page .note.is-failed"), await page.js("document.querySelector('.primary').disabled")].join("|"), "Das Passwort muss 8 bis 63 Zeichen lang sein.|false");
await page.press("Passwort anzeigen");
await check("the password can be shown", () => page.js("(i => i.type + ':' + i.value)(document.querySelector('.page input'))"), "text:kurz");
await page.timing({ wifiConnectTimeout: 2500, wifiConnectPoll: 300 });
await page.type("Passwort", "falsch-123");
await page.pressTwice("Verbinden");
await check("connecting: told, the button pale", async () => [await page.text(".page .note"), await page.js("document.querySelector('.primary').disabled")].join("|"), "Verbinde mit Gastnetz …|true");
await check("no connection after the waiting time: the failure and a hint at the password", () => page.text(".page .note.is-failed"), "Die Verbindung kam nicht zustande. Stimmt das Passwort?", { timeout: 10000 });
await ok("... and the network did not become known", (await page.js("window.wifiFake.known.join()")) === "Beispielnetz");
await ok("the double tap sent the credentials once", page.requestsTo("/api/v2/wifi", "POST").filter(request => request.body.includes("falsch")).length === 1);
await page.type("Passwort", "anderes-netz-123");
await page.key("Enter");
await check("the frame went into the network and answers here no more: said so, not the password", () => page.text(".page .note.is-failed"), "Aludra antwortet hier nicht mehr. Ist es jetzt im Netz „Gastnetz“? Dann dieses Gerät auch damit verbinden.", { timeout: 10000 });
await page.js("(window.wifiFake.gone = false, 1)");
await page.type("Passwort", "richtig-123");
await page.key("Enter");
await check("the right password: connected, back at the networks, the new one on top", async () => [await page.title(), await page.text(".page .group .row .row-name"), await stored()].join("|"), "WLAN|Gastnetz|Gastnetz", { timeout: 10000 });
await check("... and it is no longer among the others", () => page.js("[...document.querySelectorAll('.page .group')[1].querySelectorAll('.row-name')].map(e => e.textContent).join()"), "Beispielnetz,Werkstatt,Leseecke,Gartenhaus");
await check("the network the frame was in before is marked as known", () => page.js("(r => r.querySelector('.row-value').textContent + '|' + Boolean(r.querySelector('.lock')) + '|' + r.getAttribute('aria-label'))(document.querySelectorAll('.page .group')[1].querySelector('.row'))"), "Bekannt|false|Beispielnetz, bekannt");

// An open network connects at once.
await page.js("(window.wifiFake.holdJoin = true, 1)");
await page.press("Leseecke, offen");
await check("an open network: connecting is told on the page, the others are pale", async () => [await page.text(".page .note"), (await page.row("Werkstatt")).off].join("|"), "Verbinde mit Leseecke …|true");
await page.js("(window.wifiFake.holdJoin = false, 1)");
await check("connected to the open network, the attempt is over", async () => [await page.text(".page .group .row .row-name"), await stored(), await page.text(".page .note")].join("|"), "Leseecke|Leseecke|", { timeout: 10000 });

// A known network connects without asking for the password.
await page.js("(window.wifiFake.holdJoin = true, 1)");
await page.press("Beispielnetz, bekannt");
await check("a known network: connecting at once, on this page", async () => [await page.path(), await page.text(".page .note")].join("|"), "wifi|Verbinde mit Beispielnetz …");
await page.js("(window.wifiFake.holdJoin = false, 1)");
await check("... without a password: the frame takes the stored one", () => page.js("JSON.stringify(window.wifiFake.sent)"), JSON.stringify({ ssid: "Beispielnetz", password: null }));
await check("... connected, the attempt is over", async () => [await page.text(".page .group .row .row-name"), await stored(), await page.text(".page .note")].join("|"), "Beispielnetz|Beispielnetz|", { timeout: 10000 });
await check("... the others it knows stay known", async () => (await page.row("Bekannte Netze")).value, "3");

// Forgetting the network in use: the frame takes the next one it knows.
await page.press("Dieses WLAN vergessen");
await check("the question names the network and what follows for this page", async () => [await page.text(".dialog-title"), await page.text(".dialog-text"), (await page.texts(".dialog button")).join("/")].join("|"), "Dieses WLAN vergessen?|Aludra verbindet sich dann nicht mehr mit „Beispielnetz“. Diese Seite ist danach nicht mehr erreichbar.|Abbrechen/Vergessen");
await page.press("Abbrechen");
await ok("Abbrechen keeps the network", (await stored()) === "Beispielnetz");
const scansBefore = await page.js("window.wifiFake.scans");
await page.press("Dieses WLAN vergessen");
await page.press("Vergessen");
await check("forgotten: told, the next known network on top", async () => [await page.text(".page .note"), await page.text(".page .group .row .row-name"), await stored()].join("|"), "WLAN entfernt.|Leseecke|Leseecke");
await ok("... the network to forget was named", (await page.js("window.wifiFake.forgotten")) === "Beispielnetz");
await check("after forgetting the frame has searched again", async () => [(await page.js("window.wifiFake.scans")) - scansBefore, (await page.row("Erneut suchen")).off].join(), "1,false");

// The page of the known networks.
await page.press("Bekannte Netze");
await check("Bekannte Netze: its own page, the network in use first", async () => [await page.title(), await page.path(), (await page.rows()).join("/")].join("|"), "Bekannte Netze|wifi/known|Leseecke/Dieses Netz vergessen/Gastnetz/Dieses Netz vergessen");
await check("... the network in use says so", async () => (await page.row("Leseecke")).value, "Verbunden");
await page.press("„Gastnetz“ vergessen");
await check("forgetting asks first and names the network", async () => [await page.text(".dialog-title"), await page.text(".dialog-text")].join("|"), "Dieses Netz vergessen?|Aludra verbindet sich dann nicht mehr von selbst mit „Gastnetz“.");
await page.press("Abbrechen");
await ok("Abbrechen keeps it", (await page.js("window.wifiFake.known.join()")) === "Leseecke,Gastnetz");
await page.press("„Gastnetz“ vergessen");
await page.press("Vergessen");
await check("forgotten: told, its group is gone, the connection stays", async () => [await page.text(".page .note"), (await page.rows()).join("/"), await stored()].join("|"), "„Gastnetz“ vergessen.|Leseecke/Dieses Netz vergessen|Leseecke");
await page.press("„Leseecke“ vergessen");
await check("the network in use: the question says what follows for this page", () => page.text(".dialog-text"), "Aludra verbindet sich dann nicht mehr mit „Leseecke“. Diese Seite ist danach nicht mehr erreichbar.");
await page.press("Vergessen");
await check("none left: the page says so", async () => [await page.text(".page .status"), (await page.rows()).length].join("|"), "Aludra kennt noch kein Netz.|0");
await page.js("history.back()");
await check("back at WLAN: nothing to forget, no known networks", async () => [await page.title(), (await page.rows()).filter(name => ["Bekannte Netze", "Dieses WLAN vergessen"].includes(name)).length, String(await stored())].join("|"), "WLAN|0|null");
if (VARIANT === "desktop") await check("the list of the sections says that none is set up", () => page.text(".sidebar [aria-current=page] .row-value"), "Nicht eingerichtet");

// What a search may bring.
await check("back at WLAN the frame has searched again", async () => (await page.row("Erneut suchen")).off, false);
await page.js("window.wifiFake.mode = 'none'");
await page.press("Erneut suchen");
await check("no networks", () => page.text(".page .status"), "Keine Netzwerke gefunden. Ist der Router eingeschaltet und in Reichweite?");
await page.js("Object.assign(window.wifiFake, {mode: 'down'})");
await page.press("Erneut suchen");
await check("the search fails: a sentence instead of the list", () => page.js("(s => s && s.textContent + '|' + s.classList.contains('is-failed'))(document.querySelector('.page .status'))"), "Im Gerät ist ein Fehler aufgetreten. Bitte noch einmal versuchen.|true");
// Any change of the real state makes the page ask for it, and so see the imitated Wi-Fi.
await page.js("Object.assign(window.wifiFake, {mode: 'own', ssid: 'Beispielnetz', connected: false})");
await post("/api/v2/settings", { shuffle: false });
await check("a stored network without connection: named on top without check mark", () => page.js("(r => r && [r.querySelector('.row-name').textContent, r.classList.contains('is-checked'), (r.querySelector('.row-value') || {}).textContent].join('|'))(document.querySelector('.page .group .row'))"), "Beispielnetz|false|Nicht verbunden");
await page.js("window.wifiFake.connected = true");
await post("/api/v2/settings", { shuffle: true });
await check("connected again: the check mark is back", () => page.js("document.querySelector('.page .group .row').classList.contains('is-checked')"), true);
await page.press("Erneut suchen");
await check("only the frame's own network in reach", () => page.text(".page .status"), "Keine weiteren Netzwerke gefunden.");

await check("no errors in the page", page.errors, errors => errors.length === 0);
await finish(page);
