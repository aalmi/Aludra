// One setting of a plugin as its description declares it (docs/plugins.md),
// shown in the form that fits its type:
//   switch                    a row with a switch
//   number                    a row with the number and a stepper
//   choice                    two options: a row with both next to each other. Up to eight: a
//                             list with a check mark. More: a row that leads to such a list
//   text, secret              a row that leads to a page with a field
//   url (only a field)        a field for a web address, in place
//   place, search (one hit)   a row that leads to a search page
//   search (several hits)     the chosen entries, each with "Entfernen", and "Hinzufügen"
//   date                      a row that leads to a page with the day part by part
//   list                      a row per entry that leads to the page of the entry, and "Hinzufügen"
// The fields of a list entry are settings as well (pages/list_entry.js). There a part works in
// place: its value is the one of the entry, and text and day are set on the spot (a field in
// the row, the day part by part) instead of on a page of their own.
// The same forms as on the tablet (display/qml/app/settings/PluginSetting.qml).
import { number } from "./formats.js";
import { dayValue } from "./frame_time.js";
import { dayText, entryTitle } from "./list_entries.js";
import { dayFrom, dayPartsShown, momentRows } from "./moment_rows.js";
import { choiceRow, field, group, heading, note, radioGroupProps, row, segments, stepper, stepperValue, switchRow, textButton } from "./parts.js";
import { h } from "./render.js";
import { localized, T } from "./texts.js";

const SEGMENT_LIMIT = 2;
const LIST_LIMIT = 8;
const TEXT_MAX = "200";
// An address of a feed (service/frame_service/plugins/addresses.py, ADDRESS_MAX).
const URL_MAX = "500";
// What a field for an address is besides a text: the keyboard with "/" and ".com", no capital
// letter at the start, no corrections.
const URL_INPUT = { type: "url", inputmode: "url", autocorrect: "off", maxlength: URL_MAX };
// The forms that stand under their name as a heading instead of carrying it in a row.
const HEADED = ["list", "entries", "records", "day"];

export const pluginOf = (app, id) => app.state.plugins.find(entry => entry.id === id) || null;

// The options of a choice with their labels in the language of the frame.
export function optionsOf(app, spec) {
  return (spec.options || []).map(option => ({ value: option.value, label: localized(option.label, app.language) }));
}

function formOf(spec, inPlace) {
  if (spec.type === "switch" || spec.type === "number") return spec.type;
  if (spec.type === "choice") return spec.options.length <= SEGMENT_LIMIT ? "segment" : spec.options.length <= LIST_LIMIT || inPlace ? "list" : "link";
  if (spec.type === "list") return "records";
  if (inPlace && (spec.type === "text" || spec.type === "url")) return "field";
  if (inPlace && spec.type === "date") return "day";
  return spec.type === "search" && spec.max !== null ? "entries" : "link";
}

// What stands at the end of a row that leads to another page.
function linkValue(app, spec, value) {
  if (spec.type === "secret") return value === true ? T.stored : T.missing;
  if (spec.type === "choice") return (optionsOf(app, spec).find(option => option.value === value) || { label: "" }).label;
  if (spec.type === "place") return value ? value.name : T.notSet;
  if (spec.type === "search") return value ? value.label || value.value : T.notChosen;
  if (spec.type === "date") return dayText(value) || T.notSet;
  return value === "" || value === undefined || value === null ? T.notSet : String(value);
}

// Steps a number by one within its limits. Reads the value when called, so holding a field of
// the stepper keeps counting.
function stepNumber(spec, at, direction) {
  const value = at.read() || 0;
  const lowest = spec.min === null ? -Infinity : spec.min;
  const highest = spec.max === null ? Infinity : spec.max;
  const next = Math.max(lowest, Math.min(highest, value + direction));
  if (next !== value) at.set(next);
}

function numberRow(spec, label, at) {
  const shown = at.read() || 0;
  const step = direction => () => stepNumber(spec, at, direction);
  return row({
    title: label,
    trailing: [
      stepperValue(number(shown)),
      stepper({
        label,
        less: { glyph: T.glyphLess, label: T.less({ name: label }), step: step(-1), off: spec.min !== null && shown <= spec.min },
        more: { glyph: T.glyphMore, label: T.more({ name: label }), step: step(+1), off: spec.max !== null && shown >= spec.max },
      }),
    ],
  });
}

function entryRows(spec, at) {
  const value = at.read();
  const entries = Array.isArray(value) ? value : [];
  const without = removed => entries.filter(hit => hit.value !== removed.value);
  const rows = entries.map(hit =>
    row({
      key: hit.value,
      // The label names the hit. The value is an id, shown only where it says something.
      title: hit.label || hit.value,
      subtitle: spec.show_value === true ? hit.value : undefined,
      trailing: textButton(T.remove, { destructive: true, "aria-label": T.removeEntry({ name: hit.label || hit.value }), onclick: () => at.set(without(hit)) }),
    }),
  );
  return [...rows, row({ key: "", title: T.add, kind: "action", href: at.link(), off: entries.length >= spec.max })];
}

// The entries of a list, each leading to its page, and "Hinzufügen".
function recordRows(app, spec, at) {
  const value = at.read();
  const entries = Array.isArray(value) ? value : [];
  const rows = entries.map((entry, index) => row({ key: String(index), title: entryTitle(spec, entry, index + 1, app.language), href: at.link(index), chevron: true }));
  return [...rows, row({ key: "", title: T.add, kind: "action", href: at.link("new"), off: entries.length >= spec.max })];
}

// A text that is typed in place: a field in the row, the name of the setting as placeholder.
// A stored secret address (`secret`) never comes back: the field stays empty and says so, and
// left empty it keeps the stored one (`at.kept`, its handle).
function fieldRow(spec, label, at) {
  const value = at.read() || "";
  const kept = at.kept || "";
  const input = {
    value: value === kept ? "" : value,
    placeholder: kept ? T.stored : label,
    "aria-label": label,
    maxlength: TEXT_MAX,
    enterkeyhint: "done",
    "data-autofocus": at.focused ? "true" : null,
    // Typing draws nothing anew: the field holds what was typed.
    oninput: event => at.typed(event.target.value.trim() === "" && kept ? kept : event.target.value),
    ...(spec.type === "url" ? URL_INPUT : {}),
  };
  return h("div", { class: "row has-field" }, field(input));
}

// A day that is set in place. It always shows one (the page of the entry sees to that).
function dayRows(spec, at) {
  const withYear = spec.year !== false;
  const moment = dayFrom(at.read(), withYear, at.today);
  return momentRows({ moment, parts: dayPartsShown(withYear), onstep: next => at.set(dayValue(next)) });
}

function formRows(app, spec, label, form, at) {
  const value = at.read();
  if (form === "switch") return [switchRow({ title: label, on: value === true, onchange: at.set })];
  if (form === "number") return [numberRow(spec, label, at)];
  if (form === "segment") return [row({ title: label, trailing: segments({ label, options: optionsOf(app, spec), value, onchoose: at.set }) })];
  if (form === "list") return optionsOf(app, spec).map(option => choiceRow({ key: option.value, title: option.label, checked: option.value === value, onclick: () => at.set(option.value) }));
  if (form === "entries") return entryRows(spec, at);
  if (form === "records") return recordRows(app, spec, at);
  if (form === "field") return [fieldRow(spec, label, at)];
  if (form === "day") return dayRows(spec, at);
  return [row({ title: label, value: linkValue(app, spec, value), href: at.link(), chevron: true })];
}

function part(app, spec, at) {
  const label = localized(spec.label, app.language);
  const form = formOf(spec, at.inPlace === true);
  const rows = formRows(app, spec, label, form, at);
  const key = `setting:${spec.key}`;
  return [
    HEADED.includes(form) ? heading(label) : null,
    group(form === "list" ? { key, ...radioGroupProps(label) } : { key }, rows),
    note(localized(spec.hint, app.language)),
    note(at.kept ? T.secretStoredHint : ""),
    note(spec.reveals ? T.secretRevealed : ""),
  ];
}

// The part of a plugin's page for one setting. `entry`: the plugin as the state lists it,
// `spec`: the setting as `describe` lists it, `link(which)`: the address of the page it may
// lead to (`which`: the place of an entry of a list, or "new").
export function settingPart(app, entry, spec, link) {
  const read = () => app.edits.pluginValue(pluginOf(app, entry.id), spec.key);
  const set = next => app.edits.changePlugin(entry.id, { [spec.key]: next });
  return part(app, spec, { read, set, link });
}

// The part for one field of a list entry, set in place. `at`: {read(), set(value), today (the
// day of the frame, {year, month, day}), typed(text) (a text was typed, nothing needs to be
// drawn for it), focused (the field of a text gets the focus), kept (the handle of a stored
// secret address)}.
export const fieldPart = (app, spec, at) => part(app, spec, { ...at, inPlace: true });
