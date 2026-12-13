// The page as a whole: builds the parts, connects them and draws. A page (js/pages) gets this
// object and reaches everything through it.
import { whenUnpaired } from "./api.js";
import { createConnection } from "./connection.js";
import { createDescriptions } from "./descriptions.js";
import { createEdits } from "./edits.js";
import { createFreshness } from "./freshness.js";
import { createNavigation } from "./navigation.js";
import { createOverlay } from "./overlay.js";
import { beginPairing, checkPaired, takeLinkToken, watchLinkTokens } from "./pairing.js";
import { askingCountry, offerCountry } from "./country_question.js";
import { offerLanguage } from "./language_question.js";
import { offerPlaceNames } from "./place_names_question.js";
import { createPhotoList } from "./photo_list.js";
import { patch } from "./render.js";
import { resolve } from "./routes.js";
import { afterMove, shellView } from "./shell.js";
import { followLanguage } from "./language.js";
import { languageShown, T } from "./texts.js";
import { createUploads } from "./uploads.js";

const FIRST_SECTION = ["photos"];
// Inputs that hold no text the user typed.
const NOT_TEXT = new Set(["range", "checkbox", "radio", "button", "submit", "file", "hidden"]);

// The pages the address names, as far as they exist. In the wide layout the first section
// stands for "no page": something is always shown next to the list. The texts follow the
// language of the frame first.
function entriesNow(app) {
  followLanguage(app, app.state.context.language, app.state.context.country);
  const path = app.navigation.path;
  const entries = resolve(app, path);
  if (app.state && entries.length < path.length) app.navigation.replace(entries.length ? entries[entries.length - 1].path : []);
  if (!app.narrow && entries.length === 0) return resolve(app, FIRST_SECTION);
  return entries;
}

// A field being typed in, or one that holds text: the keyboard of a phone goes with a reload
// and takes the focus with it, and what was typed would be lost.
function typing(root) {
  const field = document.activeElement;
  const focused = field && (field.localName === "textarea" || (field.localName === "input" && field.type !== "range"));
  return focused || [...root.querySelectorAll("textarea, input")].some(input => !NOT_TEXT.has(input.type) && input.value !== "");
}

// Work that runs once at a time (`run`), with its failure told in the notice.
function createRunning(app) {
  const running = new Set();
  return {
    // Runs `work` unless the same work is still running: a second tap starts nothing. What
    // goes wrong is told in the notice.
    async run(name, work) {
      if (running.has(name)) return;
      running.add(name);
      app.render();
      try {
        await work();
      } catch (error) {
        app.overlay.notify(error.message, { failed: true });
      } finally {
        running.delete(name);
        app.render();
      }
    },
    busy: name => running.has(name),
    idle: () => running.size === 0,
  };
}

// Which page is on top. When it is another one the old one leaves (its place in the scrolling is
// kept for the way back) and the new one enters.
// `number` counts the pages that entered: the elements of a page that follows its subject to
// another address (navigation.replace with `follow`) stay.
function createShown(app, root) {
  let shown = { key: null, entry: null, number: 0 };
  const scrolled = new Map();
  return {
    number: () => shown.number,
    isOther: (top, key) => key !== shown.key || (top !== null && top.page !== shown.entry.page),
    follow(top, key) {
      if (top !== null && shown.entry && top.page === shown.entry.page) shown = { ...shown, key, entry: top };
    },
    unsaved: () => Boolean(shown.entry && shown.entry.page.unsaved && shown.entry.page.unsaved(app, shown.entry.params)),
    change(entry, key, back) {
      const scroller = root.querySelector(".page");
      if (shown.key !== null && scroller) scrolled.set(shown.key, scroller.scrollTop);
      if (shown.entry && shown.entry.page.leave) shown.entry.page.leave(app, shown.entry.params);
      if (entry && entry.page.enter) entry.page.enter(app, entry.params, { back });
      const move = { first: shown.key === null, back, from: shown.entry, scroll: back ? scrolled.get(key) || 0 : 0 };
      shown = { key, entry, number: shown.number + 1 };
      return move;
    },
  };
}

// The questions the frame asks the user, the language first, before anything else, then the
// country. The place names wait for the country (its question may still load its countries).
function offerQuestions(app) {
  offerLanguage(app);
  offerCountry(app);
  if (!askingCountry(app)) offerPlaceNames(app);
}

// Draws the page from the state. Several calls of one moment draw once. `direction()`: how the
// user moved last ("back" or "forward").
function createDrawing(app, root, direction) {
  const shown = createShown(app, root);
  let planned = false;
  const setClass = name => {
    if (root.className !== name) root.className = name;
  };

  function draw() {
    planned = false;
    if (!app.state) {
      setClass("app");
      // The page shown leaves (its timers stop), so that it enters only once when paired again.
      shown.change(null, null, false);
      patch(root, shellView(app, [], shown.number()));
      return;
    }
    const entries = entriesNow(app);
    const top = entries.length ? entries[entries.length - 1] : null;
    const key = top ? top.path.join("/") : "";
    if (app.navigation.followed()) shown.follow(top, key);
    const move = shown.isOther(top, key) ? shown.change(top, key, direction() === "back") : null;
    setClass(`app ${app.narrow ? "is-narrow" : "is-wide"}${app.navigation.path.length ? " is-deep" : ""}`);
    // An element that is moved loses the focus (a row of "Reihenfolge"): it gets it back.
    const focused = document.activeElement;
    patch(root, shellView(app, entries, shown.number()));
    if (focused !== document.activeElement && root.contains(focused)) focused.focus({ preventScroll: true });
    if (move) afterMove(app, root, move);
    app.freshness.settle();
    offerQuestions(app);
  }

  return {
    render() {
      if (planned) return;
      planned = true;
      Promise.resolve().then(draw);
    },
    unsaved: shown.unsaved,
  };
}

// Builds the parts behind `app` and connects them: the copy of the state, the box above the
// page, the changes on their way, the address and what the pages load.
function connectParts(app, setDirection) {
  // The descriptions of the plugins are asked for as soon as a state is there, so that
  // "Widgets" mostly finds them all when it is opened.
  const changed = () => {
    if (connection.state) app.descriptions.sync();
    app.render();
  };
  // The frame answers again after a pause (an update restarts it, however short): its page may
  // be another one.
  const connection = createConnection(changed, () => app.freshness.check());
  app.connection = connection;
  app.overlay = createOverlay(app.render);
  // A question or announcement open above the settings goes with them: it would stand above
  // the pairing and keep the focus.
  whenUnpaired(() => {
    const known = connection.state !== null;
    if (!connection.forgotten()) return;
    app.overlay.close(false);
    beginPairing(app, known);
  });
  app.edits = createEdits({ connection, changed: app.render, failed: error => app.overlay.notify(T.notSaved({ reason: error.message }), { failed: true }) });
  app.navigation = createNavigation(moved => {
    setDirection(moved);
    app.render();
  });
  app.descriptions = createDescriptions(app);
  app.photoList = createPhotoList(app);
  app.uploads = createUploads(app);
}

// `metrics`: the sizes the scripts need from the style sheet (`narrowBelow`: the width below
// which the page has one column, `largeTitleScrolled`).
export function createApp(root, metrics) {
  let direction = "forward";
  const narrow = window.matchMedia(`(max-width: ${metrics.narrowBelow - 1}px)`);
  const app = {
    metrics,
    // Taken before the navigation reads the address.
    linkToken: takeLinkToken(),
    get state() {
      return app.connection.state;
    },
    get narrow() {
      return narrow.matches;
    },
    get language() {
      return app.state ? app.state.context.language : languageShown();
    },
    back: () => app.navigation.back(),
    // Where the user is now, and back from there once an answer has come (see backFrom).
    here: () => app.navigation.path,
    backFrom: path => app.navigation.backFrom(path),
    href: (...path) => app.navigation.href(path),
  };
  const running = createRunning(app);
  const drawing = createDrawing(app, root, () => direction);
  Object.assign(app, { render: drawing.render, run: running.run, busy: running.busy });
  watchLinkTokens(app);
  connectParts(app, moved => (direction = moved));
  // Loading the page anew loses nothing: no photo or change on its way, no question open, no
  // field being typed in or holding text, nothing a page holds back (`unsaved`, a day stepped to).
  const idle = () => running.idle() && !app.uploads.running && !app.edits.pending() && !app.overlay.isOpen() && !typing(root) && !drawing.unsaved();
  app.freshness = createFreshness(idle);
  listen(app, narrow);
  return app;
}

// A change that still waits is sent when the page is left or put aside. The page is drawn anew
// when its width changes. Shown again or turned to while it asks for a code: the browser may have
// been paired in another tab meanwhile (two windows side by side are both shown all the time).
function listen(app, narrow) {
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) app.edits.flush(true);
    else if (app.connection.unpaired) checkPaired(app);
    else app.freshness.check();
  });
  window.addEventListener("focus", () => {
    if (app.connection.unpaired) checkPaired(app);
  });
  window.addEventListener("pagehide", () => app.edits.flush(true));
  narrow.addListener(app.render);
  window.addEventListener("resize", app.render);
}
