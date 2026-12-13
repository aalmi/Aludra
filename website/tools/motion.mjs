/* Scrolls through the website in headless Chrome, measures the frame times while it scrolls,
   takes pictures of the moving parts and records the scroll as a video.

   Usage: node website/tools/motion.mjs <output folder> [desktop|phone] [page, default de/]
   Needs Google Chrome, Python 3 (serves the folder) and, for the video, Docker with the tools
   image of the display (display/tools/container.sh builds it). Without Docker the frames stay.
   Chrome runs with a profile of its own in a temporary folder, never the user's profile.

   Writes <name>-scroll.mp4, <name>-portrait.png (the tablet turned), <name>-step-<n>.png (the
   showcase at each step) and prints the frame times while scrolling, next to those of an empty
   page in the same Chrome (headless Chrome may draw at a lower rate than a real screen). */

import { spawn, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const WEBSITE = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const CHROME = process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const HTTP_PORT = 8766;
const CDP_PORT = 9278;
const SHAPES = { desktop: [1440, 900, false], phone: [390, 844, true] };
const wait = ms => new Promise(done => setTimeout(done, ms));

const [out, shape = "desktop", page = "de/"] = process.argv.slice(2);
if (!out || !SHAPES[shape]) { console.error("usage: node website/tools/motion.mjs <folder> [desktop|phone] [page]"); process.exit(2); }
const [width, height, mobile] = SHAPES[shape];
mkdirSync(out, { recursive: true });
const frames = mkdtempSync(join(tmpdir(), "aludra-frames-"));
const profile = mkdtempSync(join(tmpdir(), "aludra-motion-"));
const server = spawn("python3", ["-m", "http.server", String(HTTP_PORT), "--bind", "127.0.0.1"], { cwd: WEBSITE, stdio: "ignore" });
const chrome = spawn(CHROME, ["--headless=new", `--remote-debugging-port=${CDP_PORT}`, `--user-data-dir=${profile}`,
  "--no-first-run", "--no-default-browser-check", "--hide-scrollbars", "--autoplay-policy=no-user-gesture-required",
  "about:blank"], { stdio: "ignore" });

let socket, counter = 0, frameCount = 0;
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
        if (data.method === "Page.screencastFrame") {
          const name = String(frameCount++).padStart(5, "0") + "_" + Math.round(data.params.metadata.timestamp * 1000);
          writeFileSync(join(frames, name + ".jpg"), Buffer.from(data.params.data, "base64"));
          send("Page.screencastFrameAck", { sessionId: data.params.sessionId });
          return;
        }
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

async function picture(name) {
  const shot = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(join(out, `${shape}-${name}.png`), Buffer.from(shot.data, "base64"));
}

/* Scrolls from top to bottom in the page's own frames, eased, and returns the frame times. */
const SCROLL = seconds => `new Promise(done => {
  const end = document.documentElement.scrollHeight - innerHeight;
  const times = []; let start = null, last = null;
  const ease = t => t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  function step(now) {
    if (start === null) start = now; else times.push(now - last);
    last = now;
    const share = Math.min(1, (now - start) / (${seconds} * 1000));
    scrollTo(0, end * ease(share));
    if (share < 1) requestAnimationFrame(step); else done(times);
  }
  requestAnimationFrame(step);
})`;

function report(times) {
  const sorted = [...times].sort((a, b) => a - b);
  const mean = times.reduce((a, b) => a + b, 0) / times.length;
  const p95 = sorted[Math.floor(sorted.length * 0.95)];
  const slow = times.filter(time => time > 1.5 * sorted[Math.floor(sorted.length / 2)]).length;
  const max = sorted[sorted.length - 1];
  return `frames ${times.length}, mean ${mean.toFixed(1)} ms (${(1000 / mean).toFixed(0)}/s), 95 % under ${p95.toFixed(1)} ms, longest ${max.toFixed(1)} ms, late (over 1.5 x median): ${slow}`;
}

function encode() {
  const list = spawnSync("sh", ["-c", `ls ${frames} | sort`], { encoding: "utf8" }).stdout.trim().split("\n");
  const lines = [];
  list.forEach((name, index) => {
    lines.push(`file '/frames/${name}'`);
    const next = list[index + 1];
    if (next) lines.push(`duration ${((Number(next.split("_")[1].slice(0, -4)) - Number(name.split("_")[1].slice(0, -4))) / 1000).toFixed(3)}`);
  });
  writeFileSync(join(frames, "list.txt"), lines.join("\n") + "\n");
  const result = spawnSync("docker", ["run", "--rm", "-v", `${frames}:/frames`, "-v", `${resolve(out)}:/out`,
    "aludra-display-tools:native", "ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
    "-i", "/frames/list.txt", "-vf", "fps=30,scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p", "-an",
    "-c:v", "libx264", "-crf", "26", "-movflags", "+faststart", `/out/${shape}-scroll.mp4`], { encoding: "utf8" });
  return result.status === 0 ? `${out}/${shape}-scroll.mp4` : `no video (${result.stderr || result.error})`;
}

try {
  await wait(600);
  await connect();
  await send("Page.enable");
  await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile });
  /* What this Chrome manages on an empty page: headless Chrome may run at a lower rate than a screen. */
  await send("Page.navigate", { url: "data:text/html,<body style='height:20000px;background:%23000'>" });
  await wait(1000);
  console.log(`${shape} empty page: ${report(await evaluate(SCROLL(4)))}`);
  await send("Page.navigate", { url: `http://127.0.0.1:${HTTP_PORT}/${page}` });
  await wait(3500);
  if (process.env.TRY_CSS) await evaluate(`document.head.insertAdjacentHTML("beforeend", "<style>" + ${JSON.stringify(process.env.TRY_CSS)} + "</style>"), true`);
  if (process.env.TRY_JS) console.log("try:", JSON.stringify(await evaluate(process.env.TRY_JS)));
  /* Measured first, on the fresh page as a visitor meets it, and without recording: the
     screencast slows the frames down, and so do pictures taken while recordings play. */
  const times = await evaluate(SCROLL(mobile ? 12 : 14));
  console.log(`${shape}: ${report(times)}`);
  await evaluate("scrollTo(0, 0), true");
  await wait(1500);
  if (!mobile) {
    await evaluate("document.querySelector('.hero-stage').scrollIntoView({block: 'center', behavior: 'instant'}), document.getElementById('shape-portrait').click(), true");
    await wait(1800);
    await picture("portrait");
    await evaluate("document.getElementById('shape-landscape').click(), true");
    await wait(1500);
  }
  const steps = await evaluate("[...document.querySelectorAll('.show-step')].map(s => s.getBoundingClientRect().top + scrollY + s.offsetHeight / 2 - innerHeight / 2)");
  for (const [index, top] of steps.entries()) {
    await evaluate(`scrollTo(0, ${top}), true`);
    await wait(1400);
    await picture(`step-${index + 1}`);
  }
  await evaluate("scrollTo(0, 0), true");
  await wait(1500);
  await send("Page.startScreencast", { format: "jpeg", quality: 80, maxWidth: width, maxHeight: height, everyNthFrame: 1 });
  await wait(1500);
  await evaluate(SCROLL(mobile ? 12 : 14));
  await wait(800);
  await send("Page.stopScreencast");
  console.log(encode());
} finally {
  socket?.close();
  chrome.kill();
  server.kill();
  await wait(300);
  rmSync(profile, { recursive: true, force: true });
  rmSync(frames, { recursive: true, force: true });
}
