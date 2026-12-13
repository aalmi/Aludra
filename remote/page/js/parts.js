// The building blocks of every page: one kind of list, row, switch,
// segmented control, slider, stepper, field and button. Pages are put together from these only.
import { icon, spinner } from "./icons.js";
import { decimal } from "./formats.js";
import { h } from "./render.js";
import { T } from "./texts.js";
import { TIMING } from "./timing.js";

const classes = (...names) => names.filter(Boolean).join(" ");
const present = children => children.flat(Infinity).filter(Boolean);

// A rounded group of rows. Nothing at all without rows. `tiles`: the rows carry symbol tiles.
// `class`: one of its own beside that of the group.
export function group(props, ...rows) {
  const shown = present(rows);
  if (shown.length === 0) return null;
  const { tiles, ...rest } = props || {};
  return h("div", { ...rest, class: classes("group", tiles && "has-tiles", rest.class) }, shown);
}

export const heading = (text, ...extra) => (text ? h("p", { class: "heading" }, text, extra) : null);

// The sentence below a group. `failed` shows it as an error and tells screen readers at once.
export function note(text, { failed = false, live = false } = {}) {
  if (!text) return null;
  const role = failed ? "alert" : live ? "status" : null;
  return h("p", { class: classes("note", failed && "is-failed"), role }, text);
}

// How a link to a page elsewhere opens: next to this one, which stays where it is. That page
// gets neither a hold on this one nor its address (the document says so too, `no-referrer`).
const ELSEWHERE = { target: "_blank", rel: "noopener noreferrer" };
// A text in which some words lead to a page elsewhere: plain texts and {text, url}.
export const linked = pieces => pieces.map(piece => (piece.url ? h("a", { class: "link", href: piece.url, ...ELSEWHERE }, piece.text) : piece));
// A text that may run the other way than the page (the name of a network, a plugin or a photo, a
// version, an address): isolated, so that it neither turns the row nor is torn apart by it.
export const isolated = text => (typeof text === "string" ? h("bdi", null, text) : text);

// The name of a row, with a second, quieter line below it if there is a `subtitle`.
const rowName = (title, subtitle) => h("span", { class: "row-name" }, isolated(title), subtitle ? h("span", { class: "row-subtitle" }, isolated(subtitle)) : null);

// Name and value share a line. A value that does not fit next to the name goes below it
// (list.css, `.row-main`).
function rowContent({ title, subtitle, value, plainValue, tile, chevron }) {
  const shown = value ? h("span", { class: classes("row-value", plainValue && "is-plain") }, isolated(value)) : null;
  return [tile || null, h("span", { class: "row-main" }, rowName(title, subtitle), shown), chevron ? icon("chevron", "chevron") : null];
}

// A row. With `href` it leads to another page (`external`: to a page elsewhere, which opens
// next to this one), with `onclick` it acts, otherwise it only shows. `kind`: "action" or
// "destructive". `off`: shown pale and without effect. `trailing`: what stands at its end
// instead of a value.
export function row(options) {
  const { href, external, onclick, kind, off, trailing, key, label, current } = options;
  const props = {
    key,
    class: classes("row", kind && `is-${kind}`, off && "is-off"),
    "aria-label": label,
    "aria-disabled": off ? "true" : null,
    "aria-current": current ? "page" : null,
  };
  const content = [rowContent(options), trailing || null];
  const elsewhere = external ? ELSEWHERE : null;
  if (href) return h("a", { ...props, ...elsewhere, href: off ? null : href }, content);
  if (onclick) return h("button", { ...props, type: "button", onclick, disabled: Boolean(off) }, content);
  // A name for screen readers needs a role: on a plain div they leave it out.
  return h("div", { ...props, role: label ? "group" : null }, content);
}

// A row of a list in which one entry is chosen. The chosen one carries the check mark.
export function choiceRow({ title, subtitle, checked, onclick, key }) {
  const props = { key, type: "button", role: "radio", "aria-checked": String(Boolean(checked)), onclick };
  return h(
    "button",
    { ...props, class: classes("row", checked && "is-checked") },
    rowName(title, subtitle),
    icon("check", "check"),
  );
}

// The arrow keys move the focus among the choices of a group, round at the ends, as screen
// readers announce for a radio group. They do not choose: on some pages a choice leads back
// (a hit of a search), so Space or Enter chooses, as a tap does.
// Right to left the arrow to the left leads on.
const RADIO_STEPS = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 };
function moveAmongChoices(event) {
  const sideways = event.key === "ArrowLeft" || event.key === "ArrowRight";
  const step = RADIO_STEPS[event.key] * (sideways && document.documentElement.dir === "rtl" ? -1 : 1);
  if (!step || event.altKey || event.ctrlKey || event.metaKey) return;
  const choices = [...event.currentTarget.querySelectorAll('[role="radio"]:not([disabled])')];
  const at = choices.indexOf(document.activeElement);
  if (at < 0) return;
  event.preventDefault();
  choices[(at + step + choices.length) % choices.length].focus();
}

// What a group of choices carries: its role, its name and the arrow keys.
export const radioGroupProps = label => ({ role: "radiogroup", "aria-label": label, onkeydown: moveAmongChoices });

export const choiceGroup = (label, ...rows) => group(radioGroupProps(label), rows);

// A row with a switch. The whole row switches. `subtitle`: a sentence below the name.
export function switchRow({ title, subtitle, on, onchange, off, key }) {
  const props = { key, type: "button", role: "switch", "aria-checked": String(Boolean(on)), disabled: Boolean(off) };
  return h(
    "button",
    { ...props, class: classes("row", off && "is-off"), onclick: () => onchange(!on) },
    rowName(title, subtitle),
    h("span", { class: "switch" }),
  );
}

// Fields next to each other of which one is chosen. `options`: [{value, label}].
export function segments({ label, options, value, onchoose }) {
  const index = Math.max(0, options.findIndex(option => option.value === value));
  return h(
    "div",
    { class: "segments", role: "group", "aria-label": label, style: { "--count": options.length, "--index": index } },
    options.map(option =>
      h("button", { type: "button", "aria-pressed": String(option.value === value), onclick: () => onchoose(option.value) }, option.label),
    ),
  );
}

// The slider. `start` and `end` stand at its ends (texts or drawings). `spoken` is the value in words.
export function slider({ label, min, max, step, value, spoken, oninput, start, end }) {
  const fill = max > min ? (value - min) / (max - min) : 0;
  const props = { type: "range", class: "slider", min, max, step, value: String(value), "aria-label": label, "aria-valuetext": spoken };
  const input = h("input", { ...props, style: { "--fill": fill }, oninput: event => oninput(Number(event.target.value)) });
  return h("div", { class: "row" }, start, input, end);
}

export const sliderEndText = text => h("span", { class: "slider-end", "aria-hidden": "true" }, text);
export const sliderEndIcon = (name, small) => icon(name, classes("slider-end", small && "is-small"));

const holding = { timer: 0, repeated: false };

function stopHolding() {
  clearTimeout(holding.timer);
  holding.timer = 0;
}

// Keeps stepping while a field of the stepper is held down. The step is looked up at the button
// each time: the page has drawn a new one after every step.
function startHolding(event) {
  if (event.button > 0) return;
  const button = event.currentTarget;
  const repeat = () => {
    holding.repeated = true;
    if (button.onstep && !button.disabled) button.onstep();
    holding.timer = setTimeout(repeat, TIMING.stepperRepeatInterval);
  };
  stopHolding();
  holding.repeated = false;
  holding.timer = setTimeout(repeat, TIMING.stepperRepeatDelay);
}

function stepButton(glyph, label, step, off) {
  const stepOnce = event => {
    stopHolding();
    if (!holding.repeated) event.currentTarget.onstep();
    holding.repeated = false;
  };
  const pointer = { onpointerdown: startHolding, onpointerup: stopHolding, onpointerleave: stopHolding, onpointercancel: stopHolding };
  const props = { type: "button", "aria-label": label, disabled: Boolean(off), class: off ? "is-off" : null };
  return h("button", { ...props, ...pointer, onstep: step, onclick: stepOnce }, glyph);
}

// Two fields that step a value down and up. `less` and `more`: {glyph, label, step, off}.
export function stepper({ label, less, more }) {
  return h(
    "div",
    { class: "stepper", role: "group", "aria-label": label },
    stepButton(less.glyph, less.label, less.step, less.off),
    stepButton(more.glyph, more.label, more.step, more.off),
  );
}

export const stepperValue = (text, wide) => h("span", { class: classes("stepper-value", wide && "is-wide"), "aria-live": "polite" }, text);

// An input field. `input`: its attributes (value, placeholder, type, oninput …).
export const field = input => h("input", { type: "text", autocomplete: "off", autocapitalize: "off", spellcheck: "false", ...input, class: classes("field", input.class) });

// A field for a day. Empty, the browser shows nothing in it (Safari on the iPhone) or a pattern
// of its own: `placeholder` stands there instead, like the placeholder of a text field, until a
// day is chosen or the field has the focus.
function dateField({ placeholder, ...input }) {
  const empty = !input.value;
  return h(
    "span",
    { class: "field-box" },
    field({ ...input, class: empty ? "is-empty" : null }),
    empty && placeholder ? h("span", { class: "field-placeholder", "aria-hidden": "true" }, placeholder) : null,
  );
}

// A row with a name in front of a field.
export function fieldRow({ label, input, trailing }) {
  return h("label", { class: "row has-field" }, h("span", { class: "field-label" }, label), input.type === "date" ? dateField(input) : field(input), trailing || null);
}

export const textButton = (text, props) => h("button", { type: "button", ...props, class: classes("text-button", props.destructive && "is-destructive"), destructive: null }, text);

// The search field with "Suchen" next to it. Enter searches as well.
export function searchField({ value, placeholder, oninput, onsearch, button }) {
  const submit = event => {
    event.preventDefault();
    onsearch();
  };
  const input = { value, placeholder, oninput, "aria-label": placeholder, enterkeyhint: "search", "data-autofocus": "true" };
  return h(
    "form",
    { class: "search", role: "search", onsubmit: submit },
    h("div", { class: "search-box" }, icon("search"), field(input)),
    h("button", { type: "submit", class: "text-button" }, button),
  );
}

// The main button. `kind` "quiet": on the fill of the controls, for taking something back.
export function primaryButton({ text, onclick, off, kind, type = "button" }) {
  return h("button", { type, class: classes("primary", kind && `is-${kind}`, off && "is-off"), disabled: Boolean(off), onclick }, text);
}

// The centred text for hints, empty lists, errors and waiting.
export function status({ title, text, waiting, failed }) {
  if (!title && !text && !waiting) return null;
  return h(
    "div",
    { class: classes("status", failed && "is-failed"), role: failed ? "alert" : "status" },
    waiting ? spinner() : null,
    title ? h("p", { class: "status-title" }, title) : null,
    text ? h("p", null, text) : null,
  );
}

// The four bars of a signal strength 0 to 100. The steps are those of the frame's settings:
// stronger than -55 dBm four bars, than -67 three, than -78 two, otherwise one.
export function signalBars(percent) {
  const bars = percent > 90 ? 4 : percent > 66 ? 3 : percent > 44 ? 2 : 1;
  const strokes = [1, 2, 3, 4].map(number => h("i", { class: number <= bars ? "is-on" : null }));
  return h("span", { class: "signal", role: "img", "aria-label": T.signalStrength({ bars, most: strokes.length }) }, strokes);
}

const MEGABYTES_PER_GIGABYTE = 1024;

// "870 MB", "5,2 GB": free room as the service names it in megabytes.
export function storageText(megabytes) {
  if (megabytes <= MEGABYTES_PER_GIGABYTE) return T.storage.megabytes({ value: megabytes });
  return T.storage.gigabytes({ value: decimal(megabytes / MEGABYTES_PER_GIGABYTE, 1) });
}

export const tile = (name, drawn) => h("span", { class: `tile tile-${name}` }, drawn || icon(name));

// The tile of a plugin in the colour its description names.
export const pluginTile = (color, drawn) => h("span", { class: "tile", style: color ? { "--tile-color": color } : null }, drawn);

// Buttons with a short text in a row above a list, exactly one of them chosen (a "Chip"). `options`: [{value, label}]. They filter, nothing is stored.
export function chips({ label, options, value, onchoose }) {
  const chip = option =>
    h("button", { key: option.value, type: "button", class: "chip", "aria-pressed": String(option.value === value), onclick: () => onchoose(option.value) }, h("span", { class: "chip-face" }, option.label));
  return h("div", { key: "chips", class: "chips", role: "group", "aria-label": label }, options.map(chip));
}

// The small button at the end of a widget row (a "Pille"). `kind` decides its look, `label`
// says to screen readers what a press does. Without `onclick` it is a text without effect.
export function pill({ kind, text, label, onclick }) {
  const face = h("span", { class: `pill-face is-${kind}` }, text);
  if (!onclick) return h("span", { key: "pill", class: "pill" }, face);
  return h("button", { key: "pill", type: "button", class: "pill", "aria-label": label, onclick }, face);
}

// A search field that filters while it is typed in, without a button. `label` names it.
export function filterField({ value, label, placeholder, oninput }) {
  const input = { key: "filter", type: "search", value, placeholder, oninput, "aria-label": label, enterkeyhint: "search" };
  return h("div", { key: "filter-box", class: "search" }, h("div", { class: "search-box" }, icon("search"), field(input)));
}
