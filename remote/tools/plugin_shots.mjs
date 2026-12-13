// Takes a picture of the settings page of one plugin as the page for phone and computer
// generates it from the description, at phone and at desktop size, and of the pages below it
// for a day and for an entry of a list. Started by plugin_shots.py, which runs the service and
// the browser.
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { api, openPage, plugin, post, sleep } from "../tests/lib/page.mjs";

const OUT = process.env.SHOTS_OUT;
const ID = process.env.SHOTS_PLUGIN;
const SETTLE_MS = 350;
// The page of the plugin shows its switch. With the plugin on, its settings follow.
const SHOWN = "document.querySelectorAll('.page .row').length > 0";

if (!(await plugin(ID))) {
  console.log(`error: the service lists no plugin ${ID}`);
  process.exit(1);
}
await post(`/api/v2/plugins/${ID}`, { enabled: true });
// The pages below the page of the plugin that get a picture as well: the page of its first
// `date` setting and the page of a new entry of its first `list` setting, if it has such.
const described = await api(`/api/v2/plugins/${ID}/describe`);
const first = type => (described.settings || []).find(spec => spec.type === type);
const views = [["settings", `widgets/p:${ID}`]];
if (first("date")) views.push(["date", `widgets/p:${ID}/s:${first("date").key}`]);
if (first("list")) views.push(["entry", `widgets/p:${ID}/s:${first("list").key}:new`]);

let failed = false;
for (const [kind, format] of [["phone", "phone-remote"], ["desktop", "desktop-remote"]]) {
  const page = await openPage(kind);
  for (const [name, path] of views) {
    await page.load(path);
    await page.until(SHOWN, { timeout: 10000 });
    await sleep(SETTLE_MS);
    const file = `${format}-plugin-${ID}-${name}.png`;
    writeFileSync(join(OUT, file), Buffer.from((await page.send("Page.captureScreenshot", { format: "png" })).data, "base64"));
    console.log(file);
  }
  if (page.errors.length > 0) {
    console.log(`errors in the page (${format}):\n  ${page.errors.join("\n  ")}`);
    failed = true;
  }
  await page.close();
}
process.exit(failed ? 1 : 0);
