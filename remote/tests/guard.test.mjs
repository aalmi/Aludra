// The guard for browsers that are too old (js/guard.js): while the scripts have not started, an
// error of a script means the browser cannot run them and the page says so. A script that could
// not be loaded, a picture, a font or a style sheet say nothing about the browser: for a script
// the page says that the frame is out of reach and loads anew once it answers. Checked in the
// loaded page with the guard put back into its state before the start.
import { PageError } from "../../tests/lib/cdp.mjs";
import { check, finish, ok, takes } from "../../tests/lib/checks.mjs";
import { READY } from "./lib/page_common.mjs";
import { openPage, sleep } from "./lib/page.mjs";

const page = await openPage("phone");
const LOADING = "Aludra wird geladen …";
const OUTDATED = "Dieser Browser ist zu alt für diese Seite. Bitte ein aktuelles Handy oder einen aktuellen Computer verwenden.";
const UNREACHABLE = "Aludra ist gerade nicht erreichbar. Die Seite lädt neu, sobald es wieder antwortet.";
const boot = () => page.js("document.getElementById('boot').textContent");
// As before the scripts ran: no app yet, the sentence of the start in the document.
const beforeTheStart = () => page.js(`(() => { window.aludra = undefined; const old = document.getElementById("boot"); if (old) old.remove();
  const p = document.createElement("p"); p.id = "boot"; p.textContent = ${JSON.stringify(LOADING)}; p.setAttribute("data-outdated", ${JSON.stringify(OUTDATED)}); p.setAttribute("data-unreachable", ${JSON.stringify(UNREACHABLE)});
  document.body.appendChild(p); return 1; })()`);

await beforeTheStart();
await page.js("(i => { i.src = '/remote/nothing-here.png'; document.body.appendChild(i); return 1; })(document.createElement('img'))");
await page.js("(l => { l.rel = 'stylesheet'; l.href = '/remote/nothing-here.css'; document.head.appendChild(l); return 1; })(document.createElement('link'))");
await sleep(500);
await check("a picture or a style sheet that does not load says nothing about the browser", boot, LOADING);

await page.js("(window.beforeTheReload = true, 1)");
await page.js("(s => { s.src = '/remote/nothing-here.js'; document.head.appendChild(s); return 1; })(document.createElement('script'))");
await check("a script that cannot be loaded says nothing about the browser: the frame is out of reach", boot, UNREACHABLE);
await check("... and the page loads anew once the frame answers", () => page.js(`!window.beforeTheReload && ${READY}`), true, { timeout: 10000 });
await beforeTheStart();

await beforeTheStart();
await page.js("(window.dispatchEvent(new ErrorEvent('error', { message: 'SyntaxError: Unexpected token' })), 1)");
await check("an error of a script while it starts: the same", boot, OUTDATED);

// The guard keeps what went wrong for the Safari tests (WebDriver watches only after the start).
await check("... and keeps the error", () => page.js("window.aludraErrors.join(' / ')"), noted => noted.includes("SyntaxError: Unexpected token"));
await page.js("(document.body.setAttribute('style', 'color: red'), 1)");
await check("a style the Content-Security-Policy refuses is kept as well", () => page.js("window.aludraErrors.join(' / ')"), noted => /Content-Security-Policy: style-src/.test(noted), { timeout: 3000 });
await page.js("(document.body.removeAttribute('style'), window.aludraErrors.length = 0, 1)");

// Of the tests themselves: a look at the page that fails there (the element is not there) is no
// answer. A check does not take it, however little it asks, and waiting for it waits for good.
const failing = "document.querySelector('.nothing-here').textContent";
await ok("a look that fails in the page is marked as failed", (await page.js(failing)) instanceof PageError);
await ok("... a check does not take it as a changed text", !takes(await page.js(failing), text => text !== "before"));
const started = Date.now();
await page.until(failing, { timeout: 400 });
await ok("... and waiting for it waits until the time is up", Date.now() - started >= 400);
await finish(page);
