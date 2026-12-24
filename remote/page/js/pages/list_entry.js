// The page of one entry of a `list` setting of a plugin: a part per field in the form of its
// type, and for an entry that exists its place in the list and "Eintrag entfernen". The page
// works on a draft. Nothing is sent until "Sichern" (a new entry: "Hinzufügen"). Then the whole
// list goes to the service, and what it says against it stands below the fields
// (display/qml/app/settings/ListEntryPage.qml). A list with `check` (own feeds) sends a new or
// changed entry to be checked first: the frame fetches its address once and answers with the
// entry as it is stored (with the name of the feed where none was typed) or why it cannot be.
import { post } from "../api.js";
import { dayParts, dayValue, frameNow } from "../frame_time.js";
import { entryTitle } from "../list_entries.js";
import { dayFrom } from "../moment_rows.js";
import { group, note, primaryButton, row, stepper, stepperValue } from "../parts.js";
import { fieldPart, pluginOf } from "../plugin_setting.js";
import { h } from "../render.js";
import { T } from "../texts.js";
import { TIMING } from "../timing.js";

const NEW = "new";
// `draft`: field -> value as they stand on the page. `original`: the entry as it was when the
// page was entered. By this it is found again when the list changes from elsewhere. `position`:
// where the entry will stand after "Sichern", from 0. `left`: the page is on its way back.
// `checking`: the frame fetches the address of the entry (a list with `check`).
// `kept`: field -> value the entry had when the page was entered (a stored secret address is
// only a handle, it stands for the address until another one is typed).
// Every visit has an object of its own: an answer of the frame that comes after another entry was
// opened finds the one it belongs to.
const fresh = () => ({ draft: {}, kept: {}, original: "", title: "", position: 0, problem: "", today: null, left: false, sending: false, checking: false });
let local = fresh();

const indexOf = ({ which }) => (which === NEW ? -1 : Number(which));

function entriesOf(app, { id, spec }) {
  const stored = app.edits.pluginValue(pluginOf(app, id), spec.key);
  return Array.isArray(stored) ? stored : [];
}

// What a field holds when the page is entered. A day is always set: one never set starts at
// today. A choice with `follows_language` starts at the language of the frame where it is one
// of the options (the language of an own feed).
function startValue(app, field, entry) {
  const own = !entry && field.follows_language === true && (field.options || []).some(option => option.value === app.language);
  const value = entry ? entry[field.key] : own ? app.language : field.default;
  if (field.type !== "date" || dayParts(value)) return value;
  return dayValue(dayFrom("", field.year !== false, local.today));
}

function enter(app, params) {
  const { spec } = params;
  const index = indexOf(params);
  const entry = index < 0 ? null : entriesOf(app, params)[index];
  local = fresh();
  local.today = frameNow(app);
  for (const field of spec.fields) local.draft[field.key] = startValue(app, field, entry);
  local.kept = { ...local.draft };
  // An entry that is not there (an address of yesterday) has nothing to be found again by.
  local.original = entry ? JSON.stringify(entry) : null;
  local.title = index < 0 ? T.newEntry : entryTitle(spec, entry, index + 1, app.language);
  local.position = Math.max(0, index);
}

function leave(app) {
  local.left = true;
  app.back();
}

// The list may have changed from elsewhere: the entry stands at another place now (the address
// follows it, the page stays as it is with the field being typed in), or it is gone (the page
// leads back). False if there is nothing to show.
function follow(app, params, entries) {
  const index = indexOf(params);
  if (index < 0 || local.left || local.sending) return true;
  if (local.original !== null && JSON.stringify(entries[index]) === local.original) return true;
  const found = local.original === null ? -1 : entries.findIndex(entry => JSON.stringify(entry) === local.original);
  if (found < 0) {
    leave(app);
    return false;
  }
  if (local.position === index) local.position = found;
  const last = app.navigation.path[app.navigation.path.length - 1].replace(/[0-9]+$/, String(found));
  app.navigation.replace([...app.navigation.path.slice(0, -1), last], { follow: true });
  return true;
}

// The draft as it is sent: texts without blanks around them.
function cleaned(spec) {
  const entry = {};
  for (const field of spec.fields) entry[field.key] = typeof local.draft[field.key] === "string" ? local.draft[field.key].trim() : local.draft[field.key];
  return entry;
}

// The entry as the frame checked it, for a list with `check`. An entry that did not change (only
// moved) is not fetched again.
async function checked(app, { id, spec }, entry, visit) {
  if (spec.check !== true || JSON.stringify(entry) === visit.original) return entry;
  visit.checking = true;
  app.render();
  try {
    const answer = await post(`/api/v2/plugins/${encodeURIComponent(id)}/check`, { key: spec.key, entry }, { timeout: TIMING.checkTimeout });
    return answer.entry;
  } finally {
    visit.checking = false;
  }
}

// Hands the whole list to the frame. From then on the page does not follow its own change.
function store(app, { id, spec }, entries, visit) {
  return app.edits.alone(id, async () => {
    const asked = app.connection.ticket();
    const state = await post(`/api/v2/plugins/${encodeURIComponent(id)}`, { settings: { [spec.key]: entries } });
    visit.left = true;
    await app.connection.adopt(state, asked);
  });
}

function save(app, params) {
  const { spec } = params;
  const here = app.here();
  const visit = local;
  return app.run("save-setting", async () => {
    const started = indexOf(params);
    const adding = started < 0;
    let added = cleaned(spec);
    let place;
    visit.problem = "";
    visit.sending = true;
    try {
      added = await checked(app, params, added, visit);
      // Only now: the list may have changed from elsewhere while the frame fetched the address.
      const entries = entriesOf(app, params);
      const index = adding ? -1 : entries.findIndex(entry => JSON.stringify(entry) === visit.original);
      if (!adding && index < 0) {
        visit.left = true;
        app.backFrom(here);
        return;
      }
      const wanted = visit.position === started ? index : visit.position;
      const others = entries.filter((other, at) => at !== index);
      place = adding ? others.length : Math.min(wanted, others.length);
      await store(app, params, [...others.slice(0, place), added, ...others.slice(place)], visit);
    } catch (error) {
      // Stands below the fields, where the user can correct them.
      visit.problem = error.message;
      return;
    } finally {
      visit.sending = false;
    }
    if (adding) app.overlay.notify(T.entryAdded({ name: entryTitle(spec, added, place + 1, app.language) }));
    // Opened anew meanwhile, the entry has a page of its own, which follows the change.
    if (visit === local) app.backFrom(here);
  });
}

function remove(app, params) {
  if (local.left) return;
  const index = indexOf(params);
  // First, so that the page does not follow its own change.
  local.left = true;
  app.edits.changePlugin(params.id, { [params.spec.key]: entriesOf(app, params).filter((other, at) => at !== index) }, true);
  app.back();
}

// The place of the entry among the others, changed with the two fields of the stepper.
function positionRow(app, count) {
  const move = direction => () => {
    local.position = Math.max(0, Math.min(count - 1, local.position + direction));
    app.render();
  };
  return row({
    title: T.position,
    trailing: [
      stepperValue(T.positionOf({ position: local.position + 1, count })),
      stepper({
        label: T.position,
        less: { glyph: T.glyphUp, label: T.moveUp({ name: local.title }), step: move(-1), off: local.position <= 0 },
        more: { glyph: T.glyphDown, label: T.moveDown({ name: local.title }), step: move(+1), off: local.position >= count - 1 },
      }),
    ],
  });
}

function view(app, params) {
  const { spec } = params;
  const entries = entriesOf(app, params);
  if (!follow(app, params, entries)) return [];
  const adding = indexOf(params) < 0;
  local.position = Math.min(local.position, Math.max(0, entries.length - 1));
  const firstText = spec.fields.find(field => field.type === "text" || field.type === "url");
  const at = field => ({
    read: () => local.draft[field.key],
    set: value => {
      local.draft[field.key] = value;
      app.render();
    },
    typed: value => {
      local.draft[field.key] = value;
    },
    today: local.today,
    focused: adding && field === firstText,
    kept: adding || field.secret !== true ? "" : local.kept[field.key],
  });
  const submit = event => {
    event.preventDefault();
    save(app, params);
  };
  return [
    h(
      "form",
      // The service checks every value. The browser would refuse an address without "https://",
      // which the service adds.
      { onsubmit: submit, novalidate: true },
      spec.fields.map(field => fieldPart(app, field, at(field))),
      !adding && entries.length > 1 ? group({ key: "position" }, positionRow(app, entries.length)) : null,
      note(local.checking ? T.checkingEntry : ""),
      note(local.problem, { failed: true }),
      primaryButton({ text: adding ? T.add : T.save, type: "submit", off: app.busy("save-setting") }),
      adding ? null : group({ key: "remove" }, row({ kind: "destructive", title: T.removeThisEntry, onclick: () => remove(app, params) })),
    ),
  ];
}

export default {
  title: () => local.title,
  enter,
  view,
};
