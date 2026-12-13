// photos: 3
// Using the page without touch and without sight: keyboard, focus, names and roles for screen
// readers, a narrow phone, and less motion where the system asks for it.
import { check, finish, ok } from "../../tests/lib/checks.mjs";
import { openPage, post, VIEWPORTS } from "./lib/page.mjs";

await post("/api/v2/plugins/every", { enabled: true });
const PAGES = ["photos", "photos/manage", "slideshow", "display", "widgets", "widgets/p:every", "widgets/p:every/s:motto", "widgets/p:every/s:home", "widgets/p:every/s:start", "widgets/p:every/s:events:new", "widgets/main-area", "widgets/order", "wifi", "wifi/known", "general", "general/date-time"];
// In the page: every control without a name a screen reader could say.
const NAMELESS = `[...document.querySelectorAll("a, button, input:not([type=file]), [role=switch], [role=radio], [role=progressbar]")].filter(e => e.getClientRects().length).filter(e => {
  const label = e.closest("label");
  const named = (e.getAttribute("aria-label") || "").trim() || e.textContent.trim() || (label && label.textContent.trim());
  return !named;
}).map(e => e.outerHTML.slice(0, 80))`;

// ----- keyboard on a computer -----
const desktop = await openPage("desktop");
await desktop.key("Tab");
await check("Tab reaches the first section", async () => (await desktop.focused()).text, "Fotos");
await check("the focused element carries a ring of 2 in the accent colour", () => desktop.js("(s => [s.outlineStyle, s.outlineWidth, s.outlineColor].join())(getComputedStyle(document.activeElement))"), "solid,2px,rgb(10, 132, 255)");
await desktop.key("Tab");
await desktop.key("Enter");
await check("Enter opens the focused section", () => desktop.title(), "Diashow");
await check("... and the focus moves to its title, so that reading goes on there", async () => (await desktop.focused()).className, "bar-title");
await desktop.key("Tab");
await check("the next Tab reaches the first control of the page", async () => (await desktop.focused()).tag, "input");
await desktop.js("(document.activeElement.value = 2, document.activeElement.dispatchEvent(new Event('input', {bubbles: true})), 1)");
await desktop.key("Tab");
const before = (await desktop.row("Zufällige Reihenfolge")).checked;
await desktop.key(" ");
await check("the space bar switches the focused switch", async () => (await desktop.row("Zufällige Reihenfolge")).checked, before === "true" ? "false" : "true");
await check("... and it keeps the focus", async () => (await desktop.focused()).text, "Zufällige Reihenfolge");
await desktop.key(" ");
await desktop.go("widgets");
// The descriptions of the plugins come after the page. Until then a plugin made for elsewhere
// stands in the upper list, and when it moves down, so does the row a press has aimed at.
await desktop.until("aludra.state.plugins.every(entry => aludra.descriptions.described(entry.id) || aludra.descriptions.problem(entry.id))");
await desktop.press("Reihenfolge");
await desktop.js("(document.querySelectorAll('.stepper button')[1].focus(), 1)");
const moved = (await desktop.focused()).text;
await desktop.key("Enter");
await check("a row that moves keeps the focus on its field", async () => (await desktop.focused()).text, moved);
await desktop.key("Escape");
await check("Escape leads one page back", () => desktop.title(), "Widgets");
await check("... and the focus returns to the row that led there", async () => (await desktop.focused()).text, "Reihenfolge");
await desktop.key("Escape");
await check("on a section Escape does nothing on the computer", () => desktop.title(), "Widgets");
await desktop.go("general/date-time");
await desktop.js("(fields => (fields[fields.length - 1].focus(), 1))(document.querySelectorAll('.stepper button'))");
await desktop.key("Tab");
await check("on the main button the ring is white", () => desktop.js("document.activeElement.className + '|' + getComputedStyle(document.activeElement).outlineColor"), "primary|rgb(255, 255, 255)");

// ----- names and roles on every page -----
for (const path of PAGES) {
  await desktop.go(path);
  await check(`${path}: the page is there`, () => desktop.path(), path);
  await check(`${path}: every control has a name`, () => desktop.js(NAMELESS), list => list.length === 0);
}
await desktop.go("widgets/p:every");
await check("landmarks: the list is a navigation, the page the main part", () => desktop.js("[document.querySelector('nav.sidebar').getAttribute('aria-label'), document.querySelectorAll('main').length, document.querySelectorAll('h1').length, document.querySelector('.detail h2').textContent].join('|')"), "Einstellungen|1|1|Alles");
await check("drawings are hidden from screen readers", () => desktop.js("[...document.querySelectorAll('svg')].every(s => s.getAttribute('aria-hidden') === 'true')"), true);
await check("switches say their state, choices which one is chosen", () => desktop.js("[document.querySelector('[role=switch]').getAttribute('aria-checked'), document.querySelectorAll('[role=radiogroup] [role=radio][aria-checked=true]').length, document.querySelector('.segments').getAttribute('role'), document.querySelector('.segments').getAttribute('aria-label')].join('|')"), "false|1|group|Einheit");
await check("a place for notices that screen readers follow", () => desktop.js("(n => [n.getAttribute('role'), n.getAttribute('aria-live')].join())(document.querySelector('.notice'))"), "status,polite");
await check("fields are at least 16 high in type, so that iOS does not zoom in", async () => { await desktop.go("widgets/p:every/s:motto"); return desktop.js("Math.min(...[...document.querySelectorAll('.page input.field')].map(i => parseFloat(getComputedStyle(i).fontSize)))"); }, size => size >= 16);


// ----- fields: a ring round the row, a placeholder one can read (WCAG AA, 4.5 : 1) -----
// The contrast of the placeholder of the first field of the page against what lies under it.
const PLACEHOLDER_CONTRAST = `(field => {
  const parse = text => (text.match(/[\\d.]+/g) || []).map(Number);
  const over = (top, under) => { const alpha = top.length > 3 ? top[3] : 1; return [0, 1, 2].map(i => top[i] * alpha + under[i] * (1 - alpha)); };
  const layers = [];
  for (let e = field; e; e = e.parentElement) layers.unshift(parse(getComputedStyle(e).backgroundColor));
  const ground = layers.reduce((under, layer) => over(layer, under), [0, 0, 0]);
  const text = over(parse(getComputedStyle(field, "::placeholder").color), ground);
  const light = colour => colour.map(v => v / 255).map(v => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
  const [high, low] = [light(text), light(ground)].sort((a, b) => b - a);
  return (high + 0.05) / (low + 0.05);
})(document.querySelector(".page input.field"))`;
for (const path of ["widgets/p:every/s:motto", "widgets/p:every/s:home"]) {
  await desktop.go(path);
  await check(`${path}: the placeholder can be read`, () => desktop.js(PLACEHOLDER_CONTRAST), contrast => contrast >= 4.5);
}
await desktop.go("widgets/p:every/s:motto");
await desktop.js("(document.querySelector('.page input.field').focus(), 1)");
await check("a field in a row: the ring goes round the row", () => desktop.js("(s => [s.outlineStyle, s.outlineWidth, s.outlineColor].join())(getComputedStyle(document.activeElement.closest('.row')))"), "solid,2px,rgb(10, 132, 255)");

// ----- choices: the arrow keys move among them, Space chooses -----
await desktop.go("widgets/p:every");
const radios = "[...document.activeElement.closest('[role=radiogroup]').querySelectorAll('[role=radio]')]";
const focusedChoice = () => desktop.js(`${radios}.indexOf(document.activeElement)`);
await desktop.js("(document.querySelector('[role=radiogroup] [role=radio]').focus(), 1)");
const chosenBefore = await desktop.js(`${radios}.map(e => e.getAttribute('aria-checked')).join()`);
await desktop.key("ArrowDown");
await check("ArrowDown moves the focus to the next choice", focusedChoice, 1);
await check("... without choosing it", () => desktop.js(`${radios}.map(e => e.getAttribute('aria-checked')).join()`), chosenBefore);
await desktop.key("ArrowUp");
await desktop.key("ArrowUp");
await check("ArrowUp at the first choice goes round to the last", async () => (await focusedChoice()) === (await desktop.js(`${radios}.length`)) - 1, true);

// ----- a narrow phone (320 wide), with touch targets large enough -----
const small = await openPage("small");
for (const path of ["", ...PAGES]) {
  await small.go(path);
  await check(`320 wide, ${path || "list"}: nothing is wider than the window`, async () => [await small.path(), ...(await small.sideways())].join(), path);
}
await small.go("photos/manage");
await small.pressSelector(".photo");
await check("320 wide: the selection bar wraps instead of pushing the page sideways", async () => [(await small.sideways()).length, await small.js("document.querySelector('.selection-bar').offsetWidth <= document.querySelector('.column').offsetWidth")].join(), "0,true");
await small.go("display");
await small.press("Nachtruhe");
await check("rows and the fields of a stepper are large enough for a finger (44)", () => small.js("[Math.min(...[...document.querySelectorAll('.page .row')].map(r => r.offsetHeight)) >= 44, (b => b.getBoundingClientRect().height + 14 >= 44 && b.offsetWidth >= 44)(document.querySelector('.stepper button')), document.querySelector('.bar-button').offsetHeight >= 44].join()"), "true,true,true");
await ok("the page fits the window of the phone", (await small.js("[document.documentElement.scrollWidth, innerWidth].join()")) === `${VIEWPORTS.small[0]},${VIEWPORTS.small[0]}`);

// ----- less motion -----
await small.send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await check("where the system asks for less motion nothing moves", () => small.js("[getComputedStyle(document.querySelector('.switch'), '::after').transitionDuration, getComputedStyle(document.querySelector('.switch')).transitionDuration].join()"), "0s,0s");

await check("no errors in the pages", [...desktop.errors, ...small.errors], errors => errors.length === 0);
await finish(desktop, small);
