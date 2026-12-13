// Pairing by the QR code of the frame: the
// owner opens the code in the settings on the frame, a phone scans it, and the page that opens
// pairs itself with the token behind the `#`, without a code to type. A token the frame no
// longer takes leaves the way with the code, with a sentence that says why.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { api, openPage, post, REMOTE } from "./lib/page.mjs";

const ENDED = "Der QR-Code gilt nicht mehr. Zeige am Gerät einen neuen an oder gib den Code ein, der jetzt dort erscheint.";
const SHOWN = "Der Code steht jetzt auf dem Bildschirm des Geräts.";
const pairing = async () => (await api("/api/v2/state")).pairing;
const message = page => page.text(".pairing .note[role]");
const openLink = () => post("/api/v2/pairing/link", {});
// The bodies of what the page sent to pair itself (not what it sent to ask for a code).
const tokensSent = page => page.requests.filter(request => request.method === "POST" && request.url.endsWith("/api/v2/pairing")).map(request => request.body);
// What the camera of a phone does with the code: it opens the address, token included. The
// address of the test page stands for the one in the code.
async function scan(page, token) {
  await page.send("Page.navigate", { url: "about:blank" });
  page.requests.length = 0;
  await page.navigate(`${REMOTE}#pair=${token}`, { settle: 0 });
}
const forgetAll = async () => {
  for (const device of (await pairing()).devices) await post("/api/v2/pairing/forget", { id: device.id });
};

const page = await openPage("phone");
await page.unpair();
await forgetAll();

// The code of the frame pairs the browser that opens its address.
const link = await openLink();
ok("the frame makes a code for an address with the token behind the #", /^http:\/\/[0-9.]+(:[0-9]+)?\/#pair=[A-Za-z0-9_-]{24}$/.test(link.url), link.url);
await scan(page, link.token);
await check("scanned, the settings come without a code", () => page.count(".sidebar"), 1, { timeout: 8000 });
await check("... the token has left the address", () => page.js("location.href.includes('pair=')"), false);
await check("... and was sent to the frame once, in the body of the pairing", () => tokensSent(page), bodies => bodies.length === 1 && bodies[0] === JSON.stringify({ token: link.token }));
ok("... no address the page asked for names it", page.requests.every(request => !request.url.split("#")[0].includes(link.token)));
await check("... the frame showed no code for it", () => page.requestsTo("/api/v2/pairing/start").length, 0);
await check("... lists the new device", async () => (await pairing()).devices.length, 1);
await check("... and has closed its QR code", async () => (await pairing()).link, false);
await check("the page stands at the top, not at a page named after the token", () => page.path(), "");
await page.send("Page.navigate", { url: "about:blank" });
await page.navigate(REMOTE, { settle: 0 });
await check("the browser stays paired after a reload", () => page.count(".sidebar"), 1, { timeout: 8000 });

// A browser that is paired already and scans a code: the frame closes it, nothing else changes.
const second = await openLink();
await scan(page, second.token);
await check("a paired browser that scans keeps its settings", () => page.count(".sidebar"), 1, { timeout: 8000 });
await check("... the frame closes its QR code", async () => (await pairing()).link, false);
await check("... and lists the device once", async () => (await pairing()).devices.length, 1);

// The token was used: a second phone that opens the same address is asked for the code.
await forgetAll();
await page.unpair();
await scan(page, second.token);
await check("a used code: the page asks for the code of the frame", () => page.text(".pairing .large-title"), "Mit Aludra koppeln");
await check("... and says why", () => page.text(".pairing .pairing-link"), ENDED);
await check("... the frame shows a code to type", async () => (await pairing()).code, shown => /^[0-9]{6}$/.test(shown || ""));
await check("... which the page says", () => message(page), SHOWN);
await check("... the token has left the address here too", () => page.js("location.href.includes('pair=')"), false);
await check("... nothing of the settings shows", () => page.count(".sidebar"), 0);
const { code } = await pairing();
await page.js(`(e => { e.focus(); e.value = ${JSON.stringify(code)}; e.dispatchEvent(new Event("input", {bubbles: true})); return 1; })(document.querySelector(".pairing input"))`);
await page.press("Koppeln");
await check("the typed code pairs as ever", () => page.count(".sidebar"), 1, { timeout: 8000 });

// The address of the code reaches a page that is open already: nothing is loaded, only the part
// behind the # changes. The page pairs itself all the same and stays where it was.
await forgetAll();
await page.unpair();
await page.send("Page.navigate", { url: "about:blank" });
await page.navigate(REMOTE, { settle: 0 });
await check("an open page that is not paired asks for the code", () => message(page), SHOWN);
const late = await openLink();
await page.js(`(location.hash = ${JSON.stringify(`#pair=${late.token}`)}, 1)`);
await check("the address of the QR code pairs the open page", () => page.count(".sidebar"), 1, { timeout: 8000 });
await check("... the token has left its address as well", () => page.js("location.href.includes('pair=')"), false);
await check("... and was no page to go to", () => page.path(), "");
await post("/api/v2/pairing/cancel", {});
await page.go("general");
const again = await openLink();
await page.js(`(location.hash = ${JSON.stringify(`#pair=${again.token}`)}, 1)`);
await check("a paired page that gets the address closes the QR code of the frame", async () => (await pairing()).link, false);
await check("... and stays on the page it showed", async () => [await page.title(), await page.path()].join(), "Allgemein,general");

// Closed on the frame, the code is worth nothing at once.
await forgetAll();
await page.unpair();
const closed = await openLink();
await post("/api/v2/pairing/link/close", { token: closed.token });
await scan(page, closed.token);
await check("a code closed on the frame: the page asks for the code", () => page.text(".pairing .pairing-link"), ENDED);
await post("/api/v2/pairing/cancel", {});

// Something behind the # that is no token is an address of the page like any other.
await scan(page, "kurz");
await check("no token: nothing is sent as one", () => tokensSent(page).length, 0);
await check("... and the page asks for the code without a word on QR codes", () => page.count(".pairing .pairing-link"), 0);
await check("... once the code is asked for", () => message(page), SHOWN);
await post("/api/v2/pairing/cancel", {});

// The frame cannot be reached while the token is sent: the way with the code is left.
const lost = await openLink();
await page.fake({ before: `(path, method, body) => (path.endsWith("/api/v2/pairing") && method === "POST" && body.token ? {status: 503, body: {}} : undefined)` });
await scan(page, lost.token);
await check("a token the frame did not answer: said so", () => page.text(".pairing .pairing-link"), "Das Koppeln mit dem QR-Code hat nicht geklappt. Gib den Code ein, der jetzt auf dem Gerät erscheint.");
await check("... with the code of the frame as the way on", () => message(page), SHOWN);
await page.fake(null);
await post("/api/v2/pairing/link/close", { token: lost.token });
await post("/api/v2/pairing/cancel", {});

// A browser that keeps no cookie: the frame pairs it, the next question is answered with 401.
// The page says why. The answer of the frame is imitated, so the browser holds no cookie.
await page.fake({ before: `(path, method, body) => (path.endsWith("/api/v2/pairing") && method === "POST" && body.token ? {status: 200, body: {paired: true}} : undefined)` });
await scan(page, "A".repeat(24));
await check("a pairing the browser kept no cookie of is explained", () => message(page), "Der Code war richtig, aber dieser Browser speichert keine Cookies. Bitte Cookies für diese Seite erlauben und einen neuen Code anzeigen.");
await check("... no code is asked for by itself", () => page.requestsTo("/api/v2/pairing/start").length, 0);
await page.fake(null);

// 32 devices are paired: the page says that one has to go.
await page.fake({ before: `(path, method, body) => (path.endsWith("/api/v2/pairing") && method === "POST" && body.token ? {status: 403, body: {error: {code: "too_many_devices", message: null}}} : undefined)` });
await scan(page, "A".repeat(24));
await check("no room for another device: said so", () => page.text(".pairing .pairing-link"), "Es sind schon 32 Geräte gekoppelt. Bitte zuerst eines am Gerät entfernen (Einstellungen › Allgemein › Gekoppelte Geräte).");
await page.fake(null);
await post("/api/v2/pairing/cancel", {});
await page.pair();
await finish(page);
