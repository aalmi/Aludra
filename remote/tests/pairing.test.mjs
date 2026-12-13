// Pairing: a browser the frame does not know sees
// "Mit Aludra koppeln", asks for a code, types it and then sees the settings. A device
// the frame forgets is sent back to the code.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { api, openPage, post, REMOTE } from "./lib/page.mjs";

const pairing = async () => (await api("/api/v2/state")).pairing;
const typed = text => `(e => { e.focus(); e.value = ${JSON.stringify(text)}; e.dispatchEvent(new Event("input", {bubbles: true})); return 1; })(document.querySelector(".pairing input"))`;
const message = page => page.text(".pairing .note[role]");

const page = await openPage("phone");
await page.unpair();
await page.navigate(REMOTE, { settle: 0 });
await check("an unknown browser is asked for the code", () => page.text(".pairing .large-title"), "Mit Aludra koppeln");
await check("... and nothing of the settings shows", () => page.count(".sidebar"), 0);
await check("the frame shows a code of six digits", async () => (await pairing()).code, shown => /^[0-9]{6}$/.test(shown || ""));
await check("the page says where the code is", () => message(page), "Der Code steht jetzt auf dem Bildschirm des Geräts.");
await check("... and how long it is valid still", () => page.text(".pairing .pairing-left"), text => /^Er gilt noch (2:00|1:[0-5][0-9])\.$/.test(text || ""));
await check("the field asks for digits and may be filled in from a message", () => page.js(`(e => [e.inputMode, e.autocomplete, e.maxLength].join())(document.querySelector(".pairing input"))`), "numeric,one-time-code,6");
await check("Koppeln waits for six digits", () => page.js("document.querySelector('.pairing .primary').disabled"), true);

const { code } = await pairing();
await page.js(typed("12a3"));
await check("only digits are taken", () => page.js("document.querySelector('.pairing input').value"), "123");
const wrong = String((Number(code) + 1) % 1000000).padStart(6, "0");
await page.js(typed(wrong));
await page.press("Koppeln");
await check("a wrong code says how many tries are left", () => message(page), "Der Code stimmt nicht. Noch 4 Versuche.");
await check("... and the field is empty again", () => page.js("document.querySelector('.pairing input').value"), "");

// Sent with Enter, the field keeps the focus: it is emptied all the same, and the next code counts.
await page.js(typed(wrong));
await page.key("Enter");
await check("a wrong code sent with Enter is told as well", () => message(page), "Der Code stimmt nicht. Noch 3 Versuche.");
await check("... the field that kept the focus is empty again", () => page.js("[document.querySelector('.pairing input').value, document.activeElement === document.querySelector('.pairing input')].join()"), ",true");
await check("... and Koppeln waits for six new digits", () => page.js("document.querySelector('.pairing .primary').disabled"), true);

await page.js(typed(code));
await page.press("Koppeln");
await check("the right code opens the settings", () => page.count(".sidebar"), 1, { timeout: 8000 });
await check("the frame no longer shows the code", async () => (await pairing()).code, null);
const devices = (await pairing()).devices;
ok("the frame lists the new device", devices.length >= 2, JSON.stringify(devices));
await page.navigate(REMOTE, { settle: 0 });
await check("the browser stays paired after a reload", () => page.count(".sidebar"), 1, { timeout: 8000 });
ok("each visit asks the frame to renew the cookie", page.requestsTo("/api/v2/pairing", "GET").length >= 2);

// The clock of "Allgemein" (an interval of 20 s while the page is shown) runs once, also after
// the device was forgotten and paired again: the page left when the settings went away.
const CLOCKS = `(() => { if (!window.liveClocks) { const set = window.setInterval, clear = window.clearInterval; window.liveClocks = new Set();
  window.setInterval = (work, ms, ...rest) => { const id = set(work, ms, ...rest); if (ms === 20000) window.liveClocks.add(id); return id; };
  window.clearInterval = id => { window.liveClocks.delete(id); clear(id); }; } return 1; })()`;
const liveClocks = () => page.js("window.liveClocks.size");
await page.js(CLOCKS);
await page.go("general");
await check("the clock of Allgemein runs", liveClocks, 1);

// The newest device is the one paired just now: forgetting it on the frame sends the page back.
await post("/api/v2/pairing/forget", { id: devices[devices.length - 1].id });
await page.js("(document.dispatchEvent(new Event('visibilitychange')), 1)");
await check("a device the frame forgot is asked for a code again", () => page.text(".pairing .large-title"), "Mit Aludra koppeln", { timeout: 15000 });
await check("... and the page keeps nothing of what it knew", () => page.count(".sidebar"), 0);
await check("... and the clock of Allgemein stands", liveClocks, 0);

await check("... and a code is shown for pairing again", async () => (await pairing()).code, shown => /^[0-9]{6}$/.test(shown || ""));
await page.js(typed((await pairing()).code));
await page.press("Koppeln");
await check("paired again, the settings are back (on the page shown last)", () => page.text(".detail .bar-title"), "Allgemein", { timeout: 8000 });
await page.go("general");
await check("... and the clock of Allgemein runs once, not twice", liveClocks, 1);
const again = (await pairing()).devices;
await post("/api/v2/pairing/forget", { id: again[again.length - 1].id });
await page.js("(document.dispatchEvent(new Event('visibilitychange')), 1)");
await check("forgotten again, it is asked for a code", () => page.text(".pairing .large-title"), "Mit Aludra koppeln", { timeout: 15000 });

// A code that has ended: five wrong tries.
const fresh = (await pairing()).code;
const other = String((Number(fresh) + 1) % 1000000).padStart(6, "0");
for (let attempt = 0; attempt < 5; attempt += 1) {
  await page.js(typed(other));
  await page.press("Koppeln");
  // Until the frame has answered: the answer empties the field, also one typed into meanwhile,
  // and a try made before it would not count.
  await page.until("document.querySelector('.pairing input').value === '' && !window.aludra.busy('pairing')");
}
await check("after five wrong tries the code has ended", () => message(page), "Dieser Code gilt nicht mehr.");
await page.press("Neuen Code anzeigen");
await check("a new code can be asked for", async () => (await pairing()).code, value => /^[0-9]{6}$/.test(value || "") && value !== fresh);
await post("/api/v2/pairing/cancel", {});

// In the night rest the frame stays dark for a new code: the page says that
// someone has to tap it.
const { now, offset_s: offset } = (await api("/api/v2/state")).time;
const minute = Math.floor((now + offset) / 60);
const at = minutes => `${String(Math.floor(minutes / 60) % 24).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
await post("/api/v2/settings", { night_enabled: true, night_from: at(minute - 60 + 1440), night_until: at(minute + 60) });
await post("/api/v2/device", { action: "sleep" });
await page.navigate(REMOTE, { settle: 0 });
await check("in the night rest the page says that the code waits for a tap", () => message(page), "Auf dem Gerät ist gerade Nachtruhe. Der Code erscheint, sobald jemand auf den Bildschirm tippt.");
await check("... the frame keeps the code ready", async () => (await pairing()).code, shown => /^[0-9]{6}$/.test(shown || ""));
await check("... and its screen dark", async () => (await api("/api/v2/state")).device.screen, "night");
await check("... the countdown runs as by day", () => page.text(".pairing .pairing-left"), text => /^Er gilt noch (2:00|1:[0-5][0-9])\.$/.test(text || ""));
await post("/api/v2/pairing/cancel", {});
await post("/api/v2/settings", { night_enabled: false });
await post("/api/v2/device", { action: "wake" });

// Switched off with the power button, only the button shows the code. The test
// machine has no button, the answer of the frame is imitated.
await page.fake({ after: `(path, json) => (path.endsWith("/api/v2/pairing/start") ? Object.assign(json, { screen_woken: false, screen_reason: "switched_off" }) : undefined)` });
await page.navigate(REMOTE, { settle: 0 });
await check("switched off, the page says that the power button brings the code", () => message(page), "Der Bildschirm des Geräts ist ausgeschaltet. Der Code erscheint, sobald jemand ihn mit dem Einschaltknopf einschaltet.");
await page.fake(null);
await post("/api/v2/pairing/cancel", {});

// Asking for a code fails (the frame did not answer in time): the page offers to ask again.
await page.fake({ before: `(path, method) => (path.endsWith("/api/v2/pairing/start") && !window.startWorks ? {status: 503, body: {}} : undefined)` });
await page.navigate(REMOTE, { settle: 0 });
await check("a code that could not be asked for: told", () => page.text(".pairing .note.is-failed"), text => Boolean(text));
await check("... with the button that asks again", () => page.texts(".pairing-again button"), buttons => buttons.join() === "Neuen Code anzeigen");
await page.js("(window.startWorks = true, 1)");
await page.press("Neuen Code anzeigen");
await check("asked again: the code is shown", () => message(page), "Der Code steht jetzt auf dem Bildschirm des Geräts.");
await page.fake(null);
await post("/api/v2/pairing/cancel", {});

// Too many codes in the last hour: the frame pauses (429 with the seconds to wait), the page says
// for how many minutes, rounded up, and offers to ask again.
const paused = seconds => `(path, method) => (path.endsWith("/api/v2/pairing/start") ? {status: 429, body: {error: {code: "pairing_paused", message: null, retry_after_s: ${seconds}}}} : undefined)`;
await page.fake({ before: paused(125) });
await page.navigate(REMOTE, { settle: 0 });
await check("a paused pairing says how many minutes to wait", () => message(page), "Zu viele Codes. Bitte in 3 Minuten noch einmal.");
await check("... with the button that asks again", () => page.texts(".pairing-again button"), buttons => buttons.join() === "Neuen Code anzeigen");
await page.fake({ before: paused(30) });
await page.navigate(REMOTE, { settle: 0 });
await check("... less than a minute is told as one minute", () => message(page), "Zu viele Codes. Bitte in einer Minute noch einmal.");
await page.fake(null);

// Paired in another tab (the browser has the cookie now): shown again, the page asks the frame
// and shows the settings instead of the code.
await page.navigate(REMOTE, { settle: 0 });
await check("an unpaired page asks for the code", () => page.text(".pairing .large-title"), "Mit Aludra koppeln");
await page.pair();
await page.js("(document.dispatchEvent(new Event('visibilitychange')), 1)");
await check("paired in another tab, the page shows the settings when it is shown again", () => page.count(".sidebar"), 1, { timeout: 8000 });
await post("/api/v2/pairing/cancel", {});
// The same in a window beside the other one: it stays shown, and is turned to.
await page.unpair();
await page.navigate(REMOTE, { settle: 0 });
await check("unpaired again, the page asks for the code", () => page.text(".pairing .large-title"), "Mit Aludra koppeln");
await page.pair();
await page.js("(window.dispatchEvent(new Event('focus')), 1)");
await check("paired in a window beside it, the page shows the settings when it is turned to", () => page.count(".sidebar"), 1, { timeout: 8000 });
await post("/api/v2/pairing/cancel", {});

// A browser that keeps no cookie: the pairing works, the next question is answered with 401. The
// page says why instead of asking for a new code that would end the same way. The answer of the
// frame to the code is imitated, so the browser holds no cookie afterwards.
await page.unpair();
await page.fake({ before: `(path, method) => (path.endsWith("/api/v2/pairing") && method === "POST" ? {status: 200, body: {ok: true}} : undefined)` });
await page.navigate(REMOTE, { settle: 0 });
await check("without cookies the page asks for the code as well", () => message(page), "Der Code steht jetzt auf dem Bildschirm des Geräts.");
const starts = page.requestsTo("/api/v2/pairing/start").length;
await page.js(typed("123456"));
await page.press("Koppeln");
await check("a pairing the browser kept no cookie of is explained", () => message(page), "Der Code war richtig, aber dieser Browser speichert keine Cookies. Bitte Cookies für diese Seite erlauben und einen neuen Code anzeigen.");
await check("... no new code is asked for by itself", () => page.requestsTo("/api/v2/pairing/start").length, starts);
await check("... but the button to ask for one is there", () => page.texts(".pairing-again button"), buttons => buttons.join() === "Neuen Code anzeigen");
await page.fake(null);
await post("/api/v2/pairing/cancel", {});
await finish(page);
