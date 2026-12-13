/* Takes full-page pictures of the website in headless Chrome and reports sideways scrolling.

   Usage: node website/tools/shots.mjs <output folder> [page path, default de/] [widths…]
   Default widths: 390 768 1280 1600. Needs Google Chrome and Python 3 (serves the folder).
   Chrome runs with a profile of its own in a temporary folder, never the user's profile. */

import { spawn } from "node:child_process";
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const WEBSITE = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const CHROME = process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const HTTP_PORT = 8765;
const CDP_PORT = 9277;
const wait = ms => new Promise(done => setTimeout(done, ms));

const [out, page = "de/", ...given] = process.argv.slice(2);
if (!out) { console.error("usage: node website/tools/shots.mjs <output folder> [page] [widths…]"); process.exit(2); }
const widths = given.length ? given.map(Number) : [390, 768, 1280, 1600];
mkdirSync(out, { recursive: true });

const profile = mkdtempSync(join(tmpdir(), "aludra-shots-"));
const server = spawn("python3", ["-m", "http.server", String(HTTP_PORT), "--bind", "127.0.0.1"], { cwd: WEBSITE, stdio: "ignore" });
const chrome = spawn(CHROME, ["--headless=new", `--remote-debugging-port=${CDP_PORT}`, `--user-data-dir=${profile}`,
  "--no-first-run", "--no-default-browser-check", "--hide-scrollbars", "about:blank"], { stdio: "ignore" });

let socket, counter = 0;
const pending = new Map();
const send = (method, params = {}) => new Promise((done, fail) => {
  pending.set(++counter, [done, fail]);
  socket.send(JSON.stringify({ id: counter, method, params }));
});
const evaluate = async expression =>
  (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result.value;

async function connect() {
  for (let attempt = 0; attempt < 50; attempt++) {
    try {
      const target = await (await fetch(`http://127.0.0.1:${CDP_PORT}/json/new?about:blank`, { method: "PUT" })).json();
      socket = new WebSocket(target.webSocketDebuggerUrl);
      socket.onmessage = message => {
        const data = JSON.parse(message.data);
        if (!pending.has(data.id)) return;
        const [done, fail] = pending.get(data.id);
        pending.delete(data.id);
        data.error ? fail(new Error(data.error.message)) : done(data.result);
      };
      await new Promise(done => { socket.onopen = done; });
      return;
    } catch { await wait(200); }
  }
  throw new Error("Chrome did not start");
}

/* Elements whose text is wider than their box, and whether the page scrolls sideways. */
const PROBLEMS = `(() => {
  const found = [];
  if (document.documentElement.scrollWidth > innerWidth) found.push("page scrolls sideways: " + document.documentElement.scrollWidth);
  for (const element of document.querySelectorAll("h1,h2,h3,p,a,li,span,label,summary,dd,dt"))
    if (!element.closest(".visually-hidden") && element.scrollWidth > element.clientWidth + 1
        && getComputedStyle(element).overflow !== "visible")
      found.push("clipped: " + element.textContent.trim().slice(0, 60));
  return found;
})()`;

async function picture(width) {
  await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: width < 600 });
  await send("Page.navigate", { url: `http://127.0.0.1:${HTTP_PORT}/${page}` });
  await wait(1800);
  await evaluate("document.fonts.ready.then(() => true)");
  await evaluate("Promise.all([...document.images].map(i => (i.loading = 'eager', i.decode().catch(() => 0))))");
  await wait(1200);
  const height = await evaluate("document.documentElement.scrollHeight");
  const shot = await send("Page.captureScreenshot", {
    format: "png", captureBeyondViewport: true, clip: { x: 0, y: 0, width, height, scale: 1 } });
  const name = join(out, `${page.replace(/\W+/g, "") || "root"}-${width}.png`);
  writeFileSync(name, Buffer.from(shot.data, "base64"));
  const problems = await evaluate(PROBLEMS);
  console.log(`${name} (${height}px)${problems.length ? "\n  " + problems.join("\n  ") : ""}`);
}

try {
  await wait(600);
  await connect();
  await send("Page.enable");
  for (const width of widths) await picture(width);
} finally {
  socket?.close();
  chrome.kill();
  server.kill();
  await wait(300);
  rmSync(profile, { recursive: true, force: true });
}
