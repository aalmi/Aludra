// country: ask
// The frame asks for its country, and the user answers on the page "Land und Region" with the
// country it has already (Germany): that is an answer too, the frame asks no more. Another page,
// whose countries do not come, keeps trying without a notice.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { api, openPage, sleep, state } from "./lib/page.mjs";

const REFUSED = `(path) => {
  if (!path.endsWith("/api/v2/countries")) return undefined;
  window.countriesAsked = (window.countriesAsked || 0) + 1;
  return {status: 503, body: {error: {code: "busy", message: "busy"}}};
}`;
const refused = await openPage("phone", { path: "photos", fake: { before: REFUSED } });
await check("the countries do not come: the page asks for them", () => refused.js("window.countriesAsked || 0"), count => count >= 1);
await sleep(500);
await ok("... without a question and without a notice", (await refused.count(".dialog")) === 0 && (await refused.notice()) === "");

const page = await openPage("phone", { path: "general/country" });
// The countries with widgets of their own depend on the plugins of the device: taken from the service.
const offered = (await api("/api/v2/countries")).offered.map(entry => entry.name);
await check("on the page of the countries the question waits", async () => (await page.rows()).join("|"), [...offered, "Anderes Land"].join("|"));
await ok("... no question stands in front of it", (await page.count(".dialog")) === 0);
await check("... the country of the frame has its check mark", async () => (await page.row("Deutschland")).checked, "true");
await page.press("Deutschland", { within: ".row" });
await check("a tap on it is sent all the same", () => page.requestsTo("/api/v2/settings", "POST").map(request => request.body), bodies => bodies.includes('{"country":"DE"}'), { timeout: 3000 });
await check("... and the frame asks no more", async () => [(await state()).context.country, (await state()).context.country_ask].join(), "DE,false", { timeout: 3000 });
await page.go("photos");
await ok("... nor does the page", (await page.count(".dialog")) === 0);
await ok("no errors in the pages", (await page.pageErrors()).length + (await refused.pageErrors()).length === 0, [...(await page.pageErrors()), ...(await refused.pageErrors())].join(" | "));
await finish(page, refused);
