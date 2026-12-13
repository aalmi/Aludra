// After an update of the frame its page is another one: the addresses of the files carry their
// version, and a page loaded before would go on with the old scripts
// against the new service. When the frame answers again after a pause (an update restarts it)
// and when the page is shown again, the document is asked which version it names now. A page of
// another version is loaded anew as soon as nothing would be lost by that.
import { TIMING } from "./timing.js";

const VERSION = /\/remote\/([0-9a-f]+)\/js\/main\.js/;

function versionIn(text) {
  const found = VERSION.exec(text);
  return found ? found[1] : null;
}

// `idle()` tells whether the page may be loaded anew now (nothing on its way, nothing typed).
export function createFreshness(idle) {
  const own = versionIn((document.querySelector("script[type=module]") || { src: "" }).src);
  let outdated = false;
  let asking = false;

  // Loads the page anew if it is outdated and nothing would be lost. Otherwise waits for the
  // next call (the app calls it whenever it draws).
  function settle() {
    if (outdated && idle()) window.location.reload();
  }

  async function check() {
    if (own === null || asking || outdated) return;
    asking = true;
    // A frame that went away again names nothing: the next time it answers is the next chance.
    // Nor does one that does not answer in time: a question that hangs would stop every later one.
    const giveUp = new AbortController();
    const timer = setTimeout(() => giveUp.abort(), TIMING.stateTimeout);
    const served = await fetch("/", { cache: "no-store", signal: giveUp.signal }).then(
      response => response.text().then(versionIn),
      () => null,
    );
    clearTimeout(timer);
    asking = false;
    outdated = served !== null && served !== own;
    settle();
  }

  return { check, settle };
}
