// The page and the frame over time: changes made elsewhere appear without a reload (event
// stream, or asking with `since` where no stream stands), a frame that is away is told and
// taken up again by itself, and nothing the user changed is lost on the way out.
import { readFileSync } from "node:fs";
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { ask, freezeService, openPage, PHOTOS, post, REMOTE, sleep, state } from "./lib/page.mjs";

const NO_CONNECTION = "Keine Verbindung zum Gerät. Die Seite zeigt den letzten bekannten Stand.";
const shuffle = page => async () => (await page.row("Zufällige Reihenfolge")).checked;
const stateRequests = page => page.requestsTo("/api/v2/state").length;
await post("/api/v2/settings", { shuffle: true, interval_s: 10 });

// ----- changes from elsewhere, told by the event stream -----
const phone = await openPage("phone", { path: "slideshow" });
await check("the page listens to the events of the frame", () => phone.requestsTo("/api/v2/events").length, 1);
await sleep(600);
let started = Date.now();
await post("/api/v2/settings", { shuffle: false });
await check("a change made elsewhere shows on the page", shuffle(phone), "false");
await ok("... at once (the page asks every 10 s while the stream stands)", Date.now() - started < 3000, Date.now() - started);
// A second device. The browser of the test shows one page at a time, as a phone does with its
// tabs: the one in front is live, the other catches up when it is looked at again.
const second = await openPage("desktop", { path: "slideshow" });
await second.press("Zufällige Reihenfolge");
await check("the change of the second device is stored", async () => (await state()).slideshow.shuffle, true);
await phone.send("Page.bringToFront");
await check("a change on a second device shows on the first when it is looked at again", shuffle(phone), "true");
await phone.press("Weich überblenden");
await second.send("Page.bringToFront");
await check("... and the other way round", async () => (await second.row("Weich überblenden")).checked, "false");
await second.press("Weich überblenden");
await second.close();
await phone.send("Page.bringToFront");
await phone.go("");
await ask(`/api/v2/photos?name=neu.jpg`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: readFileSync(`${PHOTOS}/bild1.jpg`) });
await check("the list of the sections follows as well: one photo more", async () => (await phone.row("Fotos")).value, "5");

// ----- without the event stream the page asks with `since` -----
const polling = await openPage("phone");
await polling.send("Network.setBlockedURLs", { urls: ["*/api/v2/events"] });
await polling.load("slideshow");
await sleep(500);
started = Date.now();
const before = stateRequests(polling);
await post("/api/v2/settings", { interval_s: 60 });
await check("no stream: the change still arrives", async () => (await polling.row("Anzeigedauer pro Foto")).value, "1 Minute", { timeout: 12000 });
await ok("... with the next question, a few seconds later", Date.now() - started < 9000, Date.now() - started);
await check("the questions name the revision the page has", () => polling.requestsTo("/api/v2/state?since=").length, count => count >= 1);
await ok("unchanged states cost one small request each", stateRequests(polling) - before <= 4, stateRequests(polling) - before);
await polling.close();
await phone.send("Page.bringToFront");

// ----- the frame is away, and back -----
await phone.go("slideshow");
await phone.timing({ pollWithoutStream: 400, pollWithStream: 400 });
await phone.js("window.aludra.connection.refresh()");
await sleep(600);
await phone.js("(window.loadedBefore = true, 1)");
await phone.offline(true);
await check("three unanswered questions: a lasting notice", () => phone.notice(), NO_CONNECTION, { timeout: 15000 });
await check("the page keeps showing the last state", async () => [await phone.title(), (await phone.row("Anzeigedauer pro Foto")).value].join("|"), "Diashow|1 Minute");
await sleep(4500);
await check("the notice stays as long as the frame is away", () => phone.notice(), NO_CONNECTION);
const was = (await phone.row("Zufällige Reihenfolge")).checked;
await phone.press("Zufällige Reihenfolge");
await check("a change that cannot be stored is taken back", shuffle(phone), was, { timeout: 8000 });
await post("/api/v2/settings", { interval_s: 300 });
await phone.offline(false);
await check("the frame answers again: the notice goes by itself", () => phone.notice(), "", { timeout: 15000 });
await check("... and the page shows what happened meanwhile", async () => (await phone.row("Anzeigedauer pro Foto")).value, "5 Minuten", { timeout: 15000 });
await ok("the frame has the same page as before: it is not loaded anew", await phone.js("window.loadedBefore === true"));
await check("the event stream is taken up again", async () => { await post("/api/v2/settings", { interval_s: 10 }); return (await phone.row("Anzeigedauer pro Foto")).value; }, "10 Sekunden", { timeout: 15000 });

// ----- a frame that hangs: every question has a time limit -----
await phone.timing({ stateTimeout: 700 });
const streamsBefore = phone.requestsTo("/api/v2/events").length;
freezeService(true);
await check("a frame that does not answer in time counts as away", () => phone.notice(), NO_CONNECTION, { timeout: 20000 });
freezeService(false);
await check("it goes on: the notice goes", () => phone.notice(), "", { timeout: 20000 });
// The stream of before reported no error (the frame only stood still), as after a power cut.
await check("... with a new event stream", () => phone.requestsTo("/api/v2/events").length, count => count > streamsBefore, { timeout: 5000 });

// ----- an answer that stops after its first lines: the time limit covers the whole answer -----
// What fetch does when its signal aborts while the body comes in: the body fails.
const STALLED_STATE = `(() => {
  const real = window.fetch;
  window.realFetch = real;
  window.fetch = (url, options = {}) => {
    if (!String(url).includes("/api/v2/state")) return real(url, options);
    const body = new ReadableStream({ start(stream) {
      stream.enqueue(new TextEncoder().encode('{"revision": '));
      options.signal.addEventListener("abort", () => stream.error(new DOMException("aborted", "AbortError")));
    } });
    return Promise.resolve(new Response(body, { status: 200, headers: { "Content-Type": "application/json" } }));
  };
  return 1;
})()`;
await phone.js(STALLED_STATE);
await check("an answer that never ends counts as no answer", () => phone.notice(), NO_CONNECTION, { timeout: 20000 });
await phone.js("(window.fetch = window.realFetch, 1)");
await check("... and the page asks on: the notice goes", () => phone.notice(), "", { timeout: 20000 });
await phone.timing({ stateTimeout: 6000, pollWithoutStream: 4000, pollWithStream: 10000 });

// ----- while the page is not visible nothing is asked -----
await phone.timing({ pollWithoutStream: 300, pollWithStream: 300 });
await phone.js("window.aludra.connection.refresh()");
await sleep(500);
await phone.js("(Object.defineProperty(document, 'hidden', {configurable: true, get: () => true}), document.dispatchEvent(new Event('visibilitychange')), 1)");
await sleep(500);
const hiddenAt = stateRequests(phone);
await sleep(1500);
await ok("a hidden page asks nothing", stateRequests(phone) === hiddenAt, stateRequests(phone) - hiddenAt);
await post("/api/v2/settings", { interval_s: 30 });
await phone.js("(delete document.hidden, document.dispatchEvent(new Event('visibilitychange')), 1)");
await check("visible again: the page catches up at once", async () => (await phone.row("Anzeigedauer pro Foto")).value, "30 Sekunden");
await phone.timing({ pollWithoutStream: 4000, pollWithStream: 10000 });

// ----- a change made just before the page is left still arrives -----
const fit = (await state()).slideshow.fit;
await phone.press("Bildschirm ausfüllen", { after: 0 });
await phone.js("(window.dispatchEvent(new Event('pagehide')), 1)");
await check("a waiting change is sent when the page is left", async () => (await state()).slideshow.fit, fit === "cover" ? "contain" : "cover");
// Leaving a page, a browser says first that it is hidden, then that it goes: sent once all the same.
const settingsPosts = () => phone.requestsTo("/api/v2/settings", "POST").length;
const postsBefore = settingsPosts();
await phone.press("Bildschirm ausfüllen", { after: 0 });
await phone.js("(Object.defineProperty(document, 'hidden', {configurable: true, get: () => true}), document.dispatchEvent(new Event('visibilitychange')), window.dispatchEvent(new Event('pagehide')), 1)");
await check("hidden, then left: the change arrives", async () => (await state()).slideshow.fit, fit);
await sleep(300);
await ok("... sent once, not once for each", settingsPosts() === postsBefore + 1, settingsPosts() - postsBefore);

// ----- the page is opened while the frame does not answer -----
const late = await openPage("phone");
await late.fake({ before: `(path) => (path.endsWith("/api/v2/state") && !window.frameIsBack ? {status: 503, body: {}} : undefined)` });
await late.send("Page.navigate", { url: "about:blank" });
await late.send("Page.navigate", { url: REMOTE });
await check("opened without an answer: the page says that it is asking", () => late.text(".boot"), "Aludra wird geladen …");
await late.timing({ pollWithoutStream: 300 });
await check("still no answer: the page says so", () => late.js("(s => s && s.textContent + '|' + s.classList.contains('is-failed'))(document.querySelector('.boot .status'))"), "Aludra ist gerade nicht erreichbar.|true", { timeout: 20000 });
await late.js("window.frameIsBack = true");
await check("the frame answers: the page comes up by itself", () => late.count(".sidebar .row"), 6, { timeout: 15000 });

// ----- after an update the frame has another page: it is loaded anew, once nothing is lost -----
const updated = await openPage("phone", { path: "slideshow" });
await updated.fake({ before: `(path, method, body, options) => {
  // A question for the state that goes unanswered once, as during a short restart of the frame.
  if (path.endsWith("/api/v2/state") && window.failOnce) throw new TypeError((window.failOnce = false, "Failed to fetch"));
  // A question for the document that hangs until the page gives it up.
  if (path === "/" && window.hangOnce) return new Promise((resolve, reject) => options.signal && options.signal.addEventListener("abort", () => reject((window.hangOnce = false, new DOMException("given up", "AbortError")))));
  return path === "/" && window.updated ? {body: "<script type=module src=/remote/0123456789ab/js/main.js></script>"} : undefined;
}` });
await updated.load("slideshow");
const reloaded = () => updated.js("!window.updated && Boolean(window.aludra && window.aludra.state)");
const showAgain = () => updated.js("(document.dispatchEvent(new Event('visibilitychange')), 1)");
await updated.js("(window.updated = true, window.aludra.overlay.ask({title: 'Frage', confirm: 'Ja'}), 1)");
await showAgain();
await sleep(800);
await ok("another version while a question is open: the page stays", !(await reloaded()));
await updated.js("(window.aludra.overlay.close(false), 1)");
await check("... and is loaded anew once the question is gone", reloaded, true, { timeout: 5000 });
await updated.js("(window.stillHere = true, 1)");
await showAgain();
await sleep(800);
await ok("the version it has now is the one the frame names: it stays", await updated.js("window.stillHere === true"));
// A restart too short for "nicht erreichbar": one question unanswered, the next one answered.
await updated.timing({ pollWithStream: 300, pollWithoutStream: 300 });
await updated.js("(window.failOnce = true, window.updated = true, 1)");
// Something changes on the frame, so that the page asks now and not at its slow pace.
await post("/api/v2/settings", { transition: !(await state()).slideshow.transition });
await check("after a short restart the version is asked for again", reloaded, true, { timeout: 8000 });
// The document does not come once: the question is given up, and the next one finds the version.
await updated.timing({ stateTimeout: 300 });
await updated.js("(window.hangOnce = true, window.aludra.freshness.check(), 1)");
await sleep(800);
await updated.js("(window.updated = true, window.aludra.freshness.check(), 1)");
await check("a question for the version that hung does not stop the next", reloaded, true, { timeout: 5000 });

// ----- a question sent after a change, read before it was made, answered after it -----
// Holds the next change, and the answer to the next question: that one tells the state of now.
const HOLD = `async (path, method) => {
  const name = method === "POST" ? "change" : path.endsWith("/api/v2/state") ? "question" : "";
  if (!window.hold || !window.hold[name]) return undefined;
  window.hold[name] = false;
  const body = name === "question" ? JSON.stringify(window.aludra.connection.state) : null;
  await new Promise(resolve => (window.release[name] = resolve));
  return body ? {body: JSON.parse(body)} : undefined;
}`;
const overtaken = await openPage("phone", { fake: { before: HOLD } });
// Without the event stream and without the regular question: only the late answer asks again.
await overtaken.send("Network.setBlockedURLs", { urls: ["*/api/v2/events"] });
await overtaken.load("slideshow");
await overtaken.timing({ pollWithoutStream: 60000, pollWithStream: 60000 });
await overtaken.js("window.aludra.connection.refresh()");
const held = name => () => overtaken.js(`Boolean(window.release.${name})`);
await check("the switch as it is stored", shuffle(overtaken), "true");
await overtaken.js("(window.release = {}, window.hold = {change: true, question: true}, 1)");
await overtaken.press("Zufällige Reihenfolge");
await check("the change is on its way", held("change"), true);
await overtaken.js("(window.aludra.connection.refresh(), 1)");
await check("... and a question after it", held("question"), true);
const asksBefore = stateRequests(overtaken);
await overtaken.js("(window.release.change(), 1)");
await check("the change is answered first", () => overtaken.js("window.aludra.connection.state.slideshow.shuffle"), false);
// Notes every state the page takes from now on.
await overtaken.js(`(() => {
  const connection = window.aludra.connection;
  let state = connection.state;
  window.seen = [];
  Object.defineProperty(connection, "state", { get: () => state, set: next => { state = next; window.seen.push(next.slideshow.shuffle); } });
  window.release.question();
  return 1;
})()`);
await sleep(800);
await check("the late answer does not bring the old value back", () => overtaken.js("window.seen.includes(true)"), false);
await check("... and the switch stays", shuffle(overtaken), "false");
await check("the state is asked for once more, at once", stateRequests(overtaken) - asksBefore, 1);
// Two changes under way: the answer that comes second may be from before the first.
const outrun = await overtaken.js(`(() => {
  const connection = window.aludra.connection;
  const [first, second] = [connection.ticket(), connection.ticket()];
  const now = connection.state;
  const old = {...now, slideshow: {...now.slideshow, shuffle: true}};
  window.seen = [];
  return connection.adopt(now, first).then(() => connection.adopt(old, second)).then(() => window.seen.includes(true));
})()`);
await check("the second of two answers does not bring the old value back", outrun, false);
await check("... and the state is asked for instead", stateRequests(overtaken) - asksBefore, 2);
await finish(overtaken);

// ----- forgotten by the frame: a state still on its way does not come back -----
const forgotten = await openPage("phone");
await check("the page knows the state", () => forgotten.js("Boolean(window.aludra.connection.state)"), true);
const lateState = await forgotten.js(`(() => {
  const connection = window.aludra.connection;
  const asked = connection.ticket();
  const known = connection.state;
  connection.forgotten();
  return connection.adopt(known, asked).then(() => connection.state === null);
})()`);
await check("a late answer after the frame forgot the browser is left out", lateState, true);
await finish(forgotten);

const quiet = errors => errors.filter(error => !/ERR_INTERNET_DISCONNECTED|ERR_FAILED|503/.test(error));
await check("no errors in the pages", [...quiet(phone.errors), ...quiet(late.errors), ...quiet(updated.errors)], errors => errors.length === 0);
await finish(phone, late, updated);
