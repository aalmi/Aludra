// Takes the pictures of every view of the page and, where a folder of reference pictures is given
// (SHOTS_REFERENCE), compares them with those. Started by shots.py, which runs the service and the
// browser. The example data are in sample_data.mjs.
// What the test machine does not have (Wi-Fi, battery, backlight, the clock of the example) is
// imitated in the page. Everything else is the real service.
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { CLOCK_MS, NETWORKS, newsLinks, PHOTOS, PLACES } from "./sample_data.mjs";
import { connect } from "../../tests/lib/cdp.mjs";
import { api, ask, openPage, post, sleep } from "../tests/lib/page.mjs";
import { compare } from "./compare.mjs";

const OUT = process.env.SHOTS_OUT;
const REFERENCE = process.env.SHOTS_REFERENCE;
const IN_DEVICE = 6;
// The example says 10:09:36 on the clock of the frame, in Berlin's summer.
const OFFSET_S = 7200;
const percent = dbm => Math.max(0, Math.min(100, 2 * (dbm + 100)));
const networks = [{ ssid: "Lakeview", signal: percent(-58), secured: true, known: true }, ...NETWORKS.map(net => ({ ssid: net.ssid, signal: percent(net.signal), secured: net.secured, known: false }))];
const known = [{ ssid: "Lakeview", secured: true, hidden: false, last_connected: CLOCK_MS / 1000 - 86400, current: true }];
const places = PLACES.map(place => ({ name: place.name, region: place.region, lat: place.lat, lon: place.lon }));
// The other languages: the main view, "Allgemein", the widgets and the photos in each, Arabic right
// to left. The language files are those the page delivers (js/texts/<language>.json).
const LANGUAGES = ["en", "es", "it", "fr", "ar"];
const BEFORE = `(path) => {
  if (path.endsWith("/api/v2/wifi/networks")) return {body: {networks: ${JSON.stringify(networks)}}};
  if (path.endsWith("/api/v2/places")) return {body: {results: ${JSON.stringify(places)}}};
  return undefined;
}`;
const AFTER = `(path, json) => {
  if (!json || !json.device) return undefined;
  Object.assign(json.device, {brightness_adjustable: true, battery: {percent: 100, charging: true}, clock_synchronised: true, software: "2026-06-01"});
  json.device.wifi = {present: true, connected: true, ssid: "Lakeview", signal: ${percent(-58)}, address: "192.168.0.42", known: ${JSON.stringify(known)}};
  json.device.storage.free_mb = 5320;
  json.time = {now: ${CLOCK_MS / 1000 - OFFSET_S}, zone: "Europe/Berlin", offset_s: ${OFFSET_S}};
  const news = json.plugins.find(entry => entry.id === "news");
  if (news && news.enabled) news.links = ${JSON.stringify(newsLinks(CLOCK_MS / 1000 - OFFSET_S))};
  return json;
}`;
const app = "window.aludra";

// The order of the widgets in the reference pictures.
const WIDGETS = ["clock", "weather", "stocks", "news", "waste", "sky"];

// Six of the example photos go into the device, as the reference pictures have them, and the
// widgets stand in their order.
async function fillDevice() {
  for (const [position, id] of WIDGETS.entries()) await post(`/api/v2/plugins/${id}`, { position });
  await post("/api/v2/plugins/waste", { settings: { street: { value: "1001", label: "Example Street" } } });
  const listed = (await api("/api/v2/photos")).photos;
  if (listed.some(photo => photo.source === "internal")) return;
  for (const [number, photo] of listed.slice(0, IN_DEVICE).entries()) {
    const picture = Buffer.from(await (await ask(`/api/v2/photos/${photo.id}/image`)).arrayBuffer());
    const query = new URLSearchParams({ name: `${PHOTOS[number].name}.jpg` });
    const answer = await ask(`/api/v2/photos?${query}`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: picture });
    if (!answer.ok) throw new Error(`upload failed: ${answer.status}`);
    await post("/api/v2/photos/caption", { ids: [(await answer.json()).id], place: PHOTOS[number].place, date: null });
  }
}

// The views: [name, path, what to do before the picture].
const VIEWS = [
  ["photos", "photos"],
  ["slideshow", "slideshow"],
  ["place-names", "slideshow/place-names"],
  ["display", "display"],
  ["widgets", "widgets"],
  ["widgets-search", "widgets", async page => { await page.type("Widgets durchsuchen", "wet"); await page.until("document.querySelectorAll('.page .widget-row').length > 3"); }],
  ["widgets-filter", "widgets", page => page.press("Aktiv", { within: ".chip" })],
  ["widgets-detail", "widgets/p:news"],
  ["widgets-links", "widgets/p:news/links"],
  ["wifi", "wifi", page => page.until("!document.querySelector('.heading .spinner') && document.querySelectorAll('.page .row').length > 4")],
  ["wifi-known", "wifi/known"],
  ["general", "general"],
  ["about", "general/about", page => page.until("document.querySelectorAll('.page .group').length === 3")],
  ["country", "general/country", page => page.until("document.querySelectorAll('.page .row').length > 2")],
  ["country-all", "general/country/all", page => page.until("document.querySelectorAll('.page .row').length > 200")],
  // The question of the first start: the state is told that the frame asks (the example has chosen).
  ["country-question", "photos", async page => {
    await page.js(`(${app}.connection.state.context.country_ask = true, ${app}.render(), 1)`);
    await page.until("Boolean(document.querySelector('.dialog-buttons.is-stacked'))", { timeout: 10000 });
  }],
  ["photos-uploading", "photos", page => page.js(`(${app}.uploads.running = {number: 2, total: 5, done: 0.34}, ${app}.render(), 1)`)],
  ["photos-manage", "photos/manage", page => page.until("(i => i.length === 6 && i.every(x => x.complete && x.naturalWidth))([...document.querySelectorAll('.photo img')])")],
  ["photos-manage-selected", null, page => page.js("([...document.querySelectorAll('.photo')].slice(1, 3).forEach(tile => tile.click()), 1)")],
  ["photos-manage-dialog-delete", null, page => page.press("Löschen")],
  ["search-results", "widgets/p:weather/frame-place", async page => { await page.type("Stadt oder Ort", "Ber"); await page.until("document.querySelectorAll('.page .row').length === 4"); }],
  ["notice-no-connection", "slideshow", page => page.js(`(${app}.connection.offline = true, ${app}.render(), 1)`)],
  // In Austria the plugins for Germany stand in "Andere Länder" (the country is set back below).
  ["widgets-others", "widgets", async page => {
    await post("/api/v2/settings", { country: "AT" });
    await page.until("Boolean(document.querySelector('.page .fold'))", { timeout: 10000 });
    await page.pressSelector(".page .fold");
    await page.js("(document.querySelector('.page .fold').scrollIntoView(), 1)");
  }],
  ["widgets-detail-elsewhere", "widgets/p:fuel"],
];

const results = [];

async function take(page, differ, format, name) {
  await page.js("(document.activeElement && document.activeElement.blur(), 1)");
  await sleep(350);
  const file = `${format}-${name}.png`;
  const shot = Buffer.from((await page.send("Page.captureScreenshot", { format: "png" })).data, "base64");
  writeFileSync(join(OUT, file), shot);
  const reference = REFERENCE ? join(REFERENCE, file) : "";
  if (!reference || !existsSync(reference)) return results.push({ file, note: "no reference picture" });
  const found = await compare(differ, readFileSync(reference), shot);
  writeFileSync(join(OUT, `compare-${file}`), found.sheet);
  const where = found.share > 0 ? `rows ${found.top} to ${found.bottom}` : "";
  return results.push({ file, note: `${(found.share * 100).toFixed(2)} % of the points differ ${where}${found.sameSize ? "" : " (another size)"}` });
}

async function shoot(kind, format, differ) {
  const page = await openPage(kind, { fake: { before: BEFORE, after: AFTER } });
  // The clock of the page stands: every picture shows the same minute.
  await page.send("Page.addScriptToEvaluateOnNewDocument", { source: "{ const now = Date.now(); Date.now = () => now; }" });
  if (kind === "phone") {
    await page.load("");
    await take(page, differ, format, "list");
  }
  for (const [name, path, prepare] of VIEWS) {
    // Every view starts from a page loaded anew, except those that continue the one before.
    if (path !== null) await page.load(path);
    if (prepare) await prepare(page);
    await take(page, differ, format, name);
  }
  await post("/api/v2/settings", { country: "DE" });
  for (const language of LANGUAGES) {
    await post("/api/v2/settings", { language });
    if (kind === "phone") {
      await page.load("");
      await take(page, differ, format, `list-${language}`);
    }
    await page.load("general");
    await take(page, differ, format, `general-${language}`);
    // The two views the website shows of the phone page (website/tools/images.py).
    await page.load("widgets");
    await take(page, differ, format, `widgets-${language}`);
    await page.load("widgets/p:news/links");
    await take(page, differ, format, `widgets-links-${language}`);
    await page.load("photos/manage");
    await VIEWS.find(([name]) => name === "photos-manage")[2](page);
    await take(page, differ, format, `photos-manage-${language}`);
  }
  await post("/api/v2/settings", { language: "de" });
  // The page keeps the language it showed last for its next start.
  await page.until("document.documentElement.lang === 'de'", { timeout: 10000 });
  if (page.errors.length > 0) console.log(`errors in the page (${format}):\n  ${page.errors.join("\n  ")}`);
  await page.close();
}

await fillDevice();
const differ = await connect({ url: null });
await shoot("phone", "phone-remote", differ);
await shoot("desktop", "desktop-remote", differ);
await differ.close();
for (const result of results) console.log(`${result.file.padEnd(48)} ${result.note}`);
process.exit(0);
