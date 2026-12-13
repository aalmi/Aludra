// The driver of a test file that runs in more than one browser (`// browsers: chrome safari`):
// Safari through WebDriver when ALUDRA_TEST_WEBDRIVER names safaridriver
// (remote/tools/safari_check.py), otherwise headless Chrome (./check remote). Both offer the
// same: openPage, and on the page js, until, load, go, back, forward, fake, pair, unpair,
// navigate, press, pressSelector, pressTwice, step, type, key, chooseFiles, the readers of
// page_common.mjs, pageErrors() and requestsTo() (both promises here).
import { ask } from "../../../tests/lib/cdp.mjs";

export { ask, post, REMOTE, sleep, until, PHOTOS, SCRATCH, VARIANT } from "../../../tests/lib/cdp.mjs";

const driver = process.env.ALUDRA_TEST_WEBDRIVER ? await import("./webdriver_page.mjs") : await import("./page.mjs");
export const openPage = driver.openPage;
export const BROWSER = process.env.ALUDRA_TEST_WEBDRIVER ? "safari" : "chrome";

export const api = async path => (await ask(path)).json();
export const state = () => api("/api/v2/state");
export const plugin = async id => (await state()).plugins.find(entry => entry.id === id);
