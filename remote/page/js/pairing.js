// "Mit Aludra koppeln": a browser that is not
// paired asks the frame for a code, the frame shows it, the user types it here. Afterwards the
// browser keeps a cookie the page never sees (HttpOnly) and the settings appear.
import { get, post } from "./api.js";
import { twoDigits } from "./formats.js";
import { followLanguage } from "./language.js";
import { fieldRow, group, note, primaryButton, textButton } from "./parts.js";
import { h } from "./render.js";
import { T } from "./texts.js";
import { TIMING } from "./timing.js";

const START = "/api/v2/pairing/start";
const PAIR = "/api/v2/pairing";
const CODE_DIGITS = 6;

// `code`: what is typed. `message`/`failed`: the sentence under the field. `expired`: the code
// on the frame is gone, a new one must be asked for. `emptied`: the field is to be emptied once
// more although it has the focus (the patch leaves a field alone that is being typed in).
// `endsAt`: when the code on the frame ends (performance.now(), which setting the clock does not
// move), 0 while that is not known. `ticker`: counts it down. `entering`: the browser was just
// paired and asks for the state with its new cookie. `linkNote`: why the QR code of the frame
// did not pair this browser, said above the field until it is paired.
const local = { code: "", message: "", failed: false, expired: false, emptied: false, endsAt: 0, ticker: 0, entering: false, linkNote: "" };
// What the QR code of the frame leaves behind the `#` of the address. The `#`
// stands in brackets so that the check for syntax of newer browsers takes it for no private field.
const LINK_TOKEN = /^[#]pair=([A-Za-z0-9_-]{16,64})$/;

const validFor = seconds => T.pairingValidFor({ minutes: Math.floor(seconds / 60), seconds: twoDigits(seconds % 60) });
const secondsLeft = () => Math.ceil((local.endsAt - performance.now()) / 1000);

function stopCountdown() {
  clearInterval(local.ticker);
  Object.assign(local, { endsAt: 0, ticker: 0 });
}

// Counts down with the frame for `remainingMs` (what the service said). At the end the page says
// that the code is gone and offers a new one, as after a try that came too late.
function startCountdown(app, remainingMs) {
  stopCountdown();
  if (typeof remainingMs !== "number") return;
  local.endsAt = performance.now() + remainingMs;
  local.ticker = setInterval(() => {
    if (secondsLeft() <= 0) {
      stopCountdown();
      Object.assign(local, { message: T.pairingCodeEnded, failed: false, expired: true });
    }
    app.render();
  }, TIMING.pairingTick);
}

function sentenceFor(error) {
  const { code, status } = error;
  if (code === "wrong_code") return error.triesLeft > 0 ? T.pairingWrongCode({ count: error.triesLeft }) : T.pairingCodeEnded;
  if (code === "no_code") return T.pairingCodeEnded;
  if (code === "too_many_tries") return T.pairingTooManyTries;
  if (code === "pairing_paused") return T.pairingPaused({ count: Math.max(1, Math.ceil(error.retryAfter / 60)) });
  if (code === "too_many_devices") return T.pairingTooManyDevices;
  return status === 0 ? T.errorUnreachable : T.errorOther;
}

// This device used its tries on the code that is shown (`too_many_tries`): the frame keeps that
// code for the others, so asking again would bring the same one. The page counts down with what
// the frame says is left and offers a new code when the time is over (startCountdown). Only if
// the frame did not say how long, the button comes at once.
function tellLocked(app, error) {
  startCountdown(app, error.remainingMs);
  Object.assign(local, { message: sentenceFor(error), failed: true, expired: !local.endsAt });
}

function tell(app, error) {
  if (error.code === "too_many_tries") return tellLocked(app, error);
  if (error.code !== "wrong_code" || error.triesLeft === 0) stopCountdown();
  local.message = sentenceFor(error);
  local.failed = true;
  local.expired = ["no_code", "pairing_paused"].includes(error.code) || (error.code === "wrong_code" && error.triesLeft === 0);
}

// Asks the frame to show a code (again). A code that is still shown stays the same.
function askForCode(app) {
  return app.run("pairing-start", async () => {
    try {
      const answer = await post(START, {});
      // In the night rest the frame stays dark until someone taps it, switched off with the power
      // button until the button switches it on.
      const reason = answer.screen_reason;
      const message = reason === "quiet_time" ? T.pairingCodeQuietTime : reason === "switched_off" ? T.pairingCodeSwitchedOff : T.pairingCodeShown;
      Object.assign(local, { message, failed: false, expired: false });
      startCountdown(app, answer.remaining_ms);
    } catch (error) {
      tell(app, error);
      // No code was shown: asking again is the one way on (the frame was out of reach a moment).
      // Not while this device has to wait for the code of the others to end.
      if (error.code !== "too_many_tries") local.expired = true;
    }
  });
}

// The frame knows this browser now: the settings come. A 401 while the state is asked for with
// the new cookie means the browser did not keep it (see beginPairing).
async function enter(app) {
  stopCountdown();
  Object.assign(local, { code: "", message: "", failed: false, expired: false, entering: true, linkNote: "" });
  try {
    await app.connection.paired();
  } finally {
    local.entering = false;
  }
}

function pair(app) {
  return app.run("pairing", async () => {
    try {
      await post(PAIR, { code: local.code });
    } catch (error) {
      tell(app, error);
      Object.assign(local, { code: "", emptied: true });
      return;
    }
    await enter(app);
  });
}

// Whether the frame knows this browser meanwhile (paired in another tab): then the settings
// come. Resolves with true if so. Asked only while the page shows the pairing, which speaks the
// language of the frame the answer names.
export async function checkPaired(app) {
  const answer = await get(PAIR).catch(() => null);
  if (answer) followLanguage(app, answer.language);
  if (!answer || answer.paired !== true || !app.connection.unpaired) return false;
  await enter(app);
  return true;
}

// The token of the QR code this page was opened with, "" without one. The browser sent it to
// nobody (it stands behind the `#`). It leaves the address at once, so that it is in no
// history, bookmark or shared link, and before the navigation reads the address as a path.
// `instead`: the address that takes its place.
export function takeLinkToken(instead = location.pathname + location.search) {
  const found = LINK_TOKEN.exec(location.hash);
  if (!found) return "";
  history.replaceState(null, "", instead);
  return found[1];
}

// The address of the QR code reaches a page that is open already (the browser turns to its tab
// instead of loading anew): only the part behind the `#` changes, and nothing is loaded. The
// token is taken before the navigation reads it as a path (so this is to be called before the
// navigation is made), and the address is again the one from before.
export function watchLinkTokens(app) {
  window.addEventListener("hashchange", event => {
    const token = takeLinkToken(event.oldURL);
    if (!token) return;
    event.stopImmediatePropagation();
    pairByLink(app, token).then(app.render);
  });
}

// Pairs this browser with the token of the QR code, without a code to type. Resolves when that
// is settled. A token the frame does not take (shown too long ago, used by another phone, closed
// on the frame) leaves the page as it is without the QR code: it will ask for a code, and says
// above the field why. A browser that is paired already sends the token as well: the frame then
// closes its QR code.
export async function pairByLink(app, token) {
  if (!token) return;
  try {
    await post(PAIR, { token });
  } catch (error) {
    local.linkNote = error.code === "too_many_devices" ? T.pairingTooManyDevices : error.code === "no_link" ? T.pairingLinkEnded : T.pairingLinkFailed;
    return;
  }
  await enter(app);
}

// The frame does not know this browser (any more): start afresh and ask for a code, unless it
// knows it meanwhile. Right after a pairing that worked, the browser refused the cookie: a new
// code would end the same way, the page says why. `known`: the page showed the settings until
// now, so what a QR code did at its start is long over.
export async function beginPairing(app, known = false) {
  if (known) local.linkNote = "";
  stopCountdown();
  if (local.entering) {
    Object.assign(local, { code: "", message: T.pairingNoCookie, failed: true, expired: true });
    app.render();
    return;
  }
  Object.assign(local, { code: "", message: "", failed: false, expired: false });
  if (await checkPaired(app)) return;
  askForCode(app);
}

// The field for the code: digits only, at most six, filled in from a message where the phone can.
function codeInput(app) {
  return {
    value: local.code,
    inputmode: "numeric",
    autocomplete: "one-time-code",
    pattern: "[0-9]*",
    maxlength: String(CODE_DIGITS),
    enterkeyhint: "go",
    "aria-describedby": "pairing-note",
    // After a wrong code: sent with Enter, the field keeps the focus and would keep the digits.
    hook: node => {
      if (!local.emptied) return;
      node.value = local.code;
      local.emptied = false;
    },
    oninput: event => {
      local.code = event.target.value.replace(/[^0-9]/g, "").slice(0, CODE_DIGITS);
      event.target.value = local.code;
      app.render();
    },
  };
}

// What stands on the page while the browser is not paired.
export function pairingView(app) {
  const submit = event => {
    event.preventDefault();
    if (local.code.length === CODE_DIGITS) pair(app);
  };
  return h(
    "main",
    { class: "pairing", key: "pairing" },
    h(
      "form",
      { class: "column", onsubmit: submit },
      h("h1", { class: "large-title" }, T.pairingTitle),
      h("p", { class: "note", id: "pairing-note" }, T.pairingHint),
      local.linkNote ? h("p", { class: "note pairing-link", key: "link" }, local.linkNote) : null,
      group({ key: "code" }, fieldRow({ label: T.pairingCode, input: codeInput(app) })),
      note(local.message, { failed: local.failed, live: true }),
      // Not a live region: it would be read out every second.
      local.endsAt && secondsLeft() > 0 ? h("p", { class: "note pairing-left" }, validFor(secondsLeft())) : null,
      primaryButton({ text: T.pairingConfirm, type: "submit", off: local.code.length !== CODE_DIGITS || app.busy("pairing") }),
      local.expired ? h("p", { class: "pairing-again" }, textButton(T.pairingNewCode, { onclick: () => askForCode(app), disabled: app.busy("pairing-start") })) : null,
    ),
  );
}
