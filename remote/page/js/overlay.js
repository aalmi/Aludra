// What lies above the page: the notice for everything that has no place of its own on a page
// and the one question box.
import { h } from "./render.js";
import { T } from "./texts.js";
import { TIMING } from "./timing.js";

function focusOnce(dialog) {
  if (dialog.contains(document.activeElement)) return;
  (dialog.querySelector("button") || dialog).focus();
}

// The answers of a box that offers a choice, one below the other: each in its own language and
// direction where it names one (a language by its own name). The preferred one is bold.
function choiceButtons(box, close) {
  const button = option =>
    h(
      "button",
      { type: "button", key: option.value, class: option.value === box.preferred ? "is-preferred" : null, lang: option.lang || null, dir: option.dir || null, onclick: () => close(option.value) },
      option.label,
    );
  return h("div", { class: "dialog-buttons is-stacked" }, box.options.map(button));
}

// The box `box` (title, text, the answers of a question) on its scrim. `close(answer)` ends it.
// A choice (`options`) has to be made: a tap beside it does not close it.
function dialogView(box, close) {
  if (box.options) return h("div", { class: "scrim", key: "scrim" }, dialogBox(box, choiceButtons(box, close)));
  const buttons = box.resolve
    ? h(
        "div",
        { class: "dialog-buttons" },
        h("button", { type: "button", onclick: () => close(false) }, box.cancel),
        h("button", { type: "button", class: box.destructive ? "is-destructive" : null, onclick: () => close(true) }, box.confirm),
      )
    : null;
  const outside = event => {
    if (event.target === event.currentTarget && box.resolve) close(false);
  };
  return h("div", { class: "scrim", key: "scrim", onclick: outside }, dialogBox(box, buttons));
}

function dialogBox(box, buttons) {
  return h(
    "div",
    { class: "dialog", role: "alertdialog", "aria-modal": "true", "aria-labelledby": "dialog-title", "aria-describedby": box.text ? "dialog-text" : null, tabindex: "-1", hook: focusOnce },
    h("p", { class: "dialog-title", id: "dialog-title" }, box.title),
    box.text ? h("p", { class: "dialog-text", id: "dialog-text" }, box.text) : null,
    buttons,
  );
}

// The sentence for a few seconds. `noticeView` draws it.
function createNotice(changed) {
  let notice = null;
  let noticeTimer = 0;

  // Shows a sentence for a few seconds.
  function notify(text, { failed = false } = {}) {
    clearTimeout(noticeTimer);
    notice = { text, failed };
    noticeTimer = setTimeout(() => {
      notice = null;
      changed();
    }, TIMING.noticeDuration);
    changed();
  }

  // The notice. `lasting` (no connection) goes before a passing one, and that before
  // `standing` (a warning of the frame that stands until the frame takes it back).
  function noticeView(lasting, standing = null) {
    const shown = lasting ? { text: lasting, failed: true } : notice || (standing ? { text: standing, failed: false } : null);
    return h("p", { class: "notice", key: "notice", role: "status", "aria-live": shown && shown.failed ? "assertive" : "polite" }, shown ? shown.text : null);
  }

  return { notify, noticeView };
}

// The one box: a question or an announcement.
function createBox(changed) {
  let box = null;
  let focusBefore = null;

  function open(next) {
    if (box === null) focusBefore = document.activeElement;
    box = next;
    changed();
  }

  // Closes the box, answering a question with `answer`, and gives the focus back.
  function close(answer = false) {
    const closed = box;
    box = null;
    if (closed && closed.resolve) closed.resolve(answer);
    if (focusBefore && document.contains(focusBefore)) focusBefore.focus();
    focusBefore = null;
    changed();
  }

  // Keeps the keyboard inside the box while it is open.
  document.addEventListener("focusin", event => {
    const dialog = document.querySelector(".dialog");
    if (box === null || !dialog || dialog.contains(event.target)) return;
    (dialog.querySelector("button") || dialog).focus();
  });
  return { open, close, current: () => box, boxView: () => (box === null ? null : dialogView(box, close)) };
}

// `changed()` is called whenever the notice or the box is another one.
export function createOverlay(changed) {
  const { notify, noticeView } = createNotice(changed);
  const { open, close, current, boxView } = createBox(changed);

  // Asks a question. Resolves to true if the user confirmed. A second question while one is
  // open is answered with "no": nothing is asked or done twice. `cancel`: the "no" of a
  // question with two answers, instead of "Abbrechen".
  function ask({ title, text, confirm, cancel = T.cancel, destructive = true }) {
    if (current() !== null) return Promise.resolve(false);
    return new Promise(resolve => open({ title, text, confirm, cancel, destructive, resolve }));
  }

  // Offers a choice that has to be made: resolves to the `value` of the option chosen, false when
  // the box was closed by the page. `options`: [{value, label, lang, dir}]. `preferred`: the
  // value of the option that is suggested, put first by the page: it is bold and has the focus.
  function choose({ title, text, options, preferred = null }) {
    if (current() !== null) return Promise.resolve(false);
    return new Promise(resolve => open({ title, text, options, preferred, resolve }));
  }

  // Shows a box without buttons (the frame restarts or switches off).
  const announce = title => open({ title });
  // A question that Escape answers with "no" (a choice has no "no").
  const isQuestion = () => current() !== null && Boolean(current().resolve) && !current().options;

  return { notify, ask, choose, announce, close, isOpen: () => current() !== null, isQuestion, boxView, noticeView };
}
