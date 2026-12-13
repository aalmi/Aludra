// photos: 6
// Pictures of the main pages in Mobile Safari on an iPhone of the iOS Simulator, in portrait
// (started by remote/tools/safari_check.py, which boots the iPhone and the service). Each page
// is checked before its picture: it came up with its title, nothing is wider than the screen,
// no error in the page. The pictures show the whole screen of the iPhone, status bar included.
import { execFileSync } from "node:child_process";
import { check, finish } from "../../tests/lib/checks.mjs";
import { openPage, post, REMOTE, sleep } from "../tests/lib/browser.mjs";

const OUT = process.env.ALUDRA_SHOTS_OUT;
const UDID = process.env.ALUDRA_TEST_SIMULATOR;
// [address behind #/, name of the picture, title of the page ("" for the list of the sections)]
const VIEWS = [
  ["", "sections", ""],
  ["general", "general", "Allgemein"],
  ["photos", "photos", "Fotos"],
  ["photos/manage", "photos-grid", "Fotos im Gerät"],
  ["widgets", "widgets", "Widgets"],
  ["widgets/p:every", "plugin-every", "Alles"],
  ["widgets/p:every/s:token", "plugin-every-secret", "Zugangsschlüssel"],
  ["wifi", "wifi", "WLAN"],
];

const page = await openPage("phone");
const picture = async name => {
  await page.js("document.fonts.ready.then(() => 1)");
  await sleep(600);
  execFileSync("xcrun", ["simctl", "io", UDID, "screenshot", `${OUT}/iphone-${name}.png`], { stdio: "ignore" });
  console.log(`     picture: ${OUT}/iphone-${name}.png`);
};
const looked = async name => {
  await check(`${name}: nothing is wider than the screen`, () => page.sideways(), list => list.length === 0);
  await picture(name);
};

await page.unpair();
await page.navigate(REMOTE, { settle: 0 });
await check("pairing: the page asks for the code", () => page.text(".pairing .large-title"), "Mit Aludra koppeln", { timeout: 10000 });
await looked("pairing");
await post("/api/v2/pairing/cancel", {});
await post("/api/v2/plugins/every", { enabled: true });
await page.pair();
for (const [path, name, title] of VIEWS) {
  await page.load(path);
  await check(`${name}: the page comes up`, async () => (title ? page.title() : page.count(".sidebar .row")), title || (count => count === 6), { timeout: 10000 });
  await looked(name);
}
await check("no errors in the pages", () => page.pageErrors(), errors => errors.length === 0);
await finish(page);
