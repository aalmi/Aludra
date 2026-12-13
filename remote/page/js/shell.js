// The frame around the pages: the list of the sections, next to
// it or instead of it the page with its bar, above both the notice and the question box.
import { icon } from "./icons.js";
import { pairingView } from "./pairing.js";
import { group, isolated, row, status, tile } from "./parts.js";
import { h } from "./render.js";
import { SECTION_GROUPS } from "./routes.js";
import { T } from "./texts.js";

function sectionRow(app, section, chosen) {
  return row({
    key: section.name,
    href: app.href(section.name),
    title: section.title(app),
    value: section.value ? section.value(app) : "",
    tile: tile(section.name),
    chevron: true,
    current: chosen,
  });
}

function sidebar(app, entries, covered) {
  const chosen = app.narrow || entries.length === 0 ? null : entries[0].page;
  const scrolled = event => {
    const list = event.currentTarget;
    list.parentNode.classList.toggle("is-scrolled", list.scrollTop > app.metrics.largeTitleScrolled);
  };
  return h(
    "nav",
    { class: "sidebar", key: "sidebar", "aria-label": T.settings, "aria-hidden": covered ? "true" : null },
    h("div", { class: "bar" }, h("p", { class: "bar-title", "aria-hidden": "true" }, T.settings)),
    h(
      "div",
      { class: "scroll", onscroll: scrolled },
      h("h1", { class: "large-title" }, T.settings),
      SECTION_GROUPS.map(sections => group({ tiles: true }, sections.map(section => sectionRow(app, section, section === chosen)))),
    ),
  );
}

// The name of the page above. "Zurück" where it does not fit next to the title. Measured again
// only when the label, the room in the bar or the font is another one: writing the text on
// every drawing would change the bar after every tap.
let fontLoads = 0;
// Registered before main.js draws anew on the same event.
if (document.fonts) document.fonts.addEventListener("loadingdone", () => (fontLoads += 1));

function backLabel(label) {
  return node => {
    const bar = node.closest(".bar");
    const room = `${label}|${bar ? getComputedStyle(bar).gridTemplateColumns : ""}|${fontLoads}`;
    if (node.measuredFor === room) return;
    node.textContent = label;
    if (node.scrollWidth > node.clientWidth) node.textContent = T.back;
    node.measuredFor = room;
  };
}

function backButton(app, entries) {
  const above = entries.length > 1 ? entries[entries.length - 2] : null;
  if (!app.narrow && above === null) return null;
  const leave = event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey) return;
    event.preventDefault();
    app.back();
  };
  const label = above ? above.page.title(app, above.params) : T.settings;
  return h(
    "a",
    { class: "bar-button", href: app.navigation.href(above ? above.path : []), onclick: leave },
    icon("back"),
    h("span", { island: true, hook: backLabel(label) }),
  );
}

// `number`: the page that entered last (app.js), the key of its elements.
function detail(app, entries, covered, number) {
  const top = entries.length ? entries[entries.length - 1] : null;
  if (top === null) return h("main", { class: "detail", key: "detail" });
  return h(
    "main",
    { class: "detail", key: "detail", "aria-hidden": covered ? "true" : null },
    h("div", { class: "bar" }, backButton(app, entries), h("h2", { class: "bar-title", tabindex: "-1" }, isolated(top.page.title(app, top.params)))),
    h("div", { class: "scroll page" }, h("div", { class: "column", key: `page-${number}` }, top.page.view(app, top.params))),
  );
}

// The sentence to a warning of the battery, null for none or an unknown one.
function batteryNotice(battery) {
  const warning = battery ? battery.warning : null;
  if (warning === "low") return T.batteryLow({ percent: battery.percent });
  if (warning === "weak_charger") return T.batteryWeakCharger;
  return warning === "shutdown" ? T.batteryShutdown : null;
}

// Everything that stands in the page. Before the first state: that the frame is being asked,
// that it does not answer, or that this browser must pair first. `number`: see detail.
export function shellView(app, entries, number) {
  if (app.connection.unpaired) return [pairingView(app), app.overlay.boxView()];
  if (!app.state) {
    const waiting = app.connection.offline ? { text: T.errorUnreachable, failed: true } : { text: T.beforeScripts.loading, waiting: true };
    return [h("main", { class: "boot", key: "boot" }, status(waiting))];
  }
  const covered = app.overlay.isOpen();
  return [
    sidebar(app, entries, covered),
    detail(app, entries, covered, number),
    app.overlay.noticeView(app.connection.offline ? T.noConnection : null, batteryNotice(app.state.device.battery)),
    app.overlay.boxView(),
  ];
}

function focusTarget(app, root, move) {
  if (move.back && move.from) {
    const link = root.querySelector(`a.row[href="${app.navigation.href(move.from.path)}"]`);
    if (link && link.getClientRects().length > 0) return link;
  }
  const field = !app.narrow && !move.back ? root.querySelector(".page [data-autofocus]") : null;
  return field || root.querySelector(app.narrow && app.navigation.path.length === 0 ? ".sidebar a.row" : ".detail .bar-title");
}

// After another page has come on top: it starts at the top (a page gone back to stands where
// it was left, 11.4), and the keyboard and screen readers continue there.
export function afterMove(app, root, move) {
  const scroller = root.querySelector(".page");
  if (scroller) scroller.scrollTop = move.scroll;
  if (move.first) return;
  const target = focusTarget(app, root, move);
  if (target) target.focus({ preventScroll: move.back });
}
