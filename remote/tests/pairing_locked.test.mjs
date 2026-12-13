// Three wrong codes from this device: the frame
// keeps the code for the others and gives this device no further try on it. The page says so,
// counts down what the code has left and offers a new one only then, since asking earlier would
// bring the same code. The tests ask from the frame itself, which has no such limit: the answer
// of the frame is imitated (the service is tested in service/tests/test_pairing_locked.py).
import { check, finish } from "../../tests/lib/checks.mjs";
import { openPage, post, REMOTE } from "./lib/page.mjs";

const SHOWN = "Der Code steht jetzt auf dem Bildschirm des Geräts.";
const LOCKED = "Von diesem Gerät kamen zu viele falsche Codes. Ein neuer Code lässt sich erst anzeigen, wenn der jetzige abgelaufen ist.";
const typed = text => `(e => { e.focus(); e.value = ${JSON.stringify(text)}; e.dispatchEvent(new Event("input", {bubbles: true})); return 1; })(document.querySelector(".pairing input"))`;
const message = page => page.text(".pairing .note[role]");
const again = page => page.count(".pairing-again button");
// The frame answers a try and asking for a code with `too_many_tries` and `values` (the source of
// an object, null: the frame answers itself).
const locking = values => `(path, method) => (method === "POST" && ${values} && /\\/api\\/v2\\/pairing(\\/start)?$/.test(path) ? {status: 429, body: {error: Object.assign({code: "too_many_tries", message: null}, ${values})}} : undefined)`;

const page = await openPage("phone");
await page.unpair();
await page.fake({ before: locking("window.locked") });
await page.navigate(REMOTE, { settle: 0 });
await check("the page asked for a code", () => message(page), SHOWN);

await page.js("(window.locked = {remaining_ms: 4000}, 1)");
await page.js(typed("123456"));
await page.press("Koppeln");
await check("too many tries from this device: said so", () => message(page), LOCKED);
await check("... as a failure", () => page.count(".pairing .note.is-failed"), 1);
await check("... the field is empty again", () => page.js("document.querySelector('.pairing input').value"), "");
await check("... the time the code has left counts down", () => page.text(".pairing .pairing-left"), text => /^Er gilt noch 0:0[1-4]\.$/.test(text || ""));
await check("... and no new code is offered, it would be the same one", () => again(page), 0);

await check("when the time is over the page says that the code is gone", () => message(page), "Dieser Code gilt nicht mehr.", { timeout: 9000 });
await check("... and offers a new one", () => page.texts(".pairing-again button"), buttons => buttons.join() === "Neuen Code anzeigen");
await check("... the countdown is gone", () => page.count(".pairing .pairing-left"), 0);
await page.js("(window.locked = null, 1)");
await post("/api/v2/pairing/cancel", {});
await page.press("Neuen Code anzeigen");
await check("the new code is shown", () => message(page), SHOWN);
await check("... and the button is gone", () => again(page), 0);

// The page loaded anew while the device has to wait: asking for a code is answered the same way.
await page.fake({ before: locking("{remaining_ms: 75000}") });
await page.navigate(REMOTE, { settle: 0 });
await check("loaded anew, the page says that this device has to wait", () => message(page), LOCKED);
await check("... for how long", () => page.text(".pairing .pairing-left"), text => /^Er gilt noch 1:1[0-5]\.$/.test(text || ""));
await check("... and offers no new code", () => again(page), 0);
await page.js(typed("123456"));
await page.press("Koppeln");
await check("a further try is answered the same way", () => message(page), LOCKED);
await check("... still without the button", () => again(page), 0);

// A frame that does not say how long: the page cannot count, the button is the one way on.
await page.fake({ before: locking("{}") });
await page.navigate(REMOTE, { settle: 0 });
await check("without the time left the sentence is the same", () => message(page), LOCKED);
await check("... and the button is there at once", () => page.texts(".pairing-again button"), buttons => buttons.join() === "Neuen Code anzeigen");
await page.fake(null);
await post("/api/v2/pairing/cancel", {});
await finish(page);
