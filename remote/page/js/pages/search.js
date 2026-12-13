// A search with its hits, for three things: the place of the frame (no `spec`), a `place`
// setting of a plugin, and a `search` setting of a plugin (its data part searches). It searches
// by itself a moment after the last key and at once on "Suchen". Choosing a hit stores it and
// leads back. For a setting with several hits the chosen one is added to the list. A single hit
// of a plugin can be taken back again ("Auswahl aufheben"). A setting with `browse` asks at once
// with an empty text and shows the suggestions of the data part. A hit's `note` is its second line
// (display/qml/app/settings/SearchPage.qml).
import { get } from "../api.js";
import { choiceGroup, choiceRow, group, linked, note, row, searchField, status } from "../parts.js";
import { pluginOf } from "../plugin_setting.js";
import { localized, T } from "../texts.js";
import { TIMING } from "../timing.js";

// `phase`: "hint", "waiting", "empty", "failed" or "hits".
// `left`: a hit was chosen and the page is on its way back. A second tap chooses nothing.
// `asking`: gives up the search under way (an AbortController), or null.
const local = { text: "", hits: [], phase: "hint", problem: "", request: 0, timer: 0, left: false, asking: null };

const COORDINATE_STEP = 0.0001;

const forPlace = spec => !spec || spec.type === "place";
const several = spec => !forPlace(spec) && spec.max !== null;
const browses = spec => !forPlace(spec) && spec.browse === true;

function current(app, { id, spec }) {
  if (!spec) return app.state.context.place;
  return app.edits.pluginValue(pluginOf(app, id), spec.key);
}

function pathOf({ id, spec }, text) {
  const query = encodeURIComponent(text);
  if (forPlace(spec)) return `/api/v2/places?q=${query}`;
  return `/api/v2/plugins/${encodeURIComponent(id)}/search?key=${encodeURIComponent(spec.key)}&q=${query}`;
}

// The service keeps coordinates with four decimals: a place is the stored one
// if it is no further from it than that rounding.
const samePoint = (one, other) => Math.abs(one.lat - other.lat) < COORDINATE_STEP && Math.abs(one.lon - other.lon) < COORDINATE_STEP;

function isChosen(app, params, value) {
  const chosen = current(app, params);
  if (forPlace(params.spec)) return Boolean(chosen) && chosen.name === value.name && samePoint(chosen, value);
  const list = several(params.spec) ? chosen || [] : chosen ? [chosen] : [];
  return list.some(hit => hit.value === value.value);
}

// A hit as a row: {title, subtitle, value (what is stored)}.
function asRow({ spec }, found) {
  if (forPlace(spec)) return { title: found.name, subtitle: found.region, value: { name: found.name, lat: found.lat, lon: found.lon } };
  // A list (of shares) is made of the values themselves. A single hit is known by its name.
  // What the data part says about a hit comes first.
  const named = several(spec) && found.label && found.label !== found.value ? found.value : "";
  const subtitle = found.note || named;
  return { title: found.label || found.value, subtitle, value: { value: found.value, label: found.label } };
}

function show(params, problem, answer) {
  const found = problem === null && Array.isArray(answer.results) ? answer.results : [];
  local.hits = found.map(entry => asRow(params, entry));
  if (problem !== null) {
    local.problem = problem;
    local.phase = "failed";
  } else if (found.length === 0) {
    local.problem = forPlace(params.spec) ? T.placeNotFound : T.nothingFound;
    local.phase = "empty";
  } else {
    local.phase = "hits";
  }
}

// The search before is of no use any more: its answer would be left out.
function giveUp() {
  clearTimeout(local.timer);
  if (local.asking) local.asking.abort();
  local.asking = null;
}

// The frame searches at most twice at a time, and the searches given up here may still be
// running there. Busy, it is asked once more after a pause before that counts as failed.
async function hitsOf(path, control) {
  try {
    return await get(path, TIMING.searchTimeout, control.signal);
  } catch (error) {
    if (error.code !== "busy" || control.signal.aborted) throw error;
  }
  await new Promise(resolve => setTimeout(resolve, TIMING.searchBusyRetry));
  return get(path, TIMING.searchTimeout, control.signal);
}

// `byHand`: the user asked for it, so a text that is too short is told.
async function search(app, params, byHand) {
  const text = local.text.trim();
  giveUp();
  local.request += 1;
  const number = local.request;
  // An empty text asks for the suggestions of a setting that makes some.
  if (text.length < TIMING.searchMinimumLength && !(text === "" && browses(params.spec))) {
    local.hits = [];
    local.problem = byHand ? T.searchTooShort : "";
    local.phase = byHand ? "empty" : "hint";
    app.render();
    return;
  }
  if (local.phase !== "hits" || byHand) local.phase = "waiting";
  app.render();
  let problem = null;
  let answer = null;
  const control = new AbortController();
  local.asking = control;
  try {
    answer = await hitsOf(pathOf(params, text), control);
  } catch (error) {
    // Shown in place of the hits. Busy twice is no fault of the device: it only searches already.
    problem = error.code === "busy" ? T.searchBusy : error.message;
  }
  if (local.asking === control) local.asking = null;
  if (number !== local.request) return;
  show(params, problem, answer);
  app.render();
}

function choose(app, params, hit) {
  const { id, spec } = params;
  if (local.left) return;
  local.left = true;
  if (!spec) {
    app.edits.change({ place: hit.value }, true);
  } else if (several(spec)) {
    const kept = (current(app, params) || []).filter(entry => entry.value !== hit.value.value);
    app.edits.changePlugin(id, { [spec.key]: [...kept, hit.value] }, true);
    app.overlay.notify(T.entryAdded({ name: hit.title }));
  } else {
    app.edits.changePlugin(id, { [spec.key]: hit.value }, true);
  }
  app.back();
}

// A plugin's single choice can be emptied again. The place of the frame is only replaced.
const clearable = (app, params) => Boolean(params.spec) && !several(params.spec) && Boolean(current(app, params));

function clear(app, { id, spec }) {
  if (local.left) return;
  local.left = true;
  app.edits.changePlugin(id, { [spec.key]: null }, true);
  app.back();
}

function enter(app, params) {
  giveUp();
  Object.assign(local, { text: "", hits: [], phase: "hint", problem: "", request: local.request + 1, left: false });
  if (!browses(params.spec)) return;
  local.phase = "waiting";
  local.timer = setTimeout(() => search(app, params, false), 0);
}

function statusOf(spec) {
  if (local.phase === "hint") return status({ text: forPlace(spec) ? T.placeSearchHint : T.searchHint });
  if (local.phase === "waiting") return status({ text: T.searching, waiting: true });
  return local.phase === "hits" ? null : status({ text: local.problem, failed: local.phase === "failed" });
}

const titleOf = (app, { spec }) => (spec ? localized(spec.label, app.language) : T.framePlace);

function view(app, params) {
  const typed = event => {
    local.text = event.target.value;
    clearTimeout(local.timer);
    local.timer = setTimeout(() => search(app, params, false), TIMING.searchDelay);
  };
  const placeholder = forPlace(params.spec) ? T.placeSearchPlaceholder : titleOf(app, params);
  const rows = local.phase === "hits" ? local.hits : [];
  return [
    searchField({ value: local.text, placeholder, oninput: typed, onsearch: () => search(app, params, true), button: T.search }),
    statusOf(params.spec),
    choiceGroup(
      titleOf(app, params),
      rows.map((hit, index) => choiceRow({ key: String(index), title: hit.title, subtitle: hit.subtitle, checked: isChosen(app, params, hit.value), onclick: () => choose(app, params, hit) })),
    ),
    // The terms of the place search ask for its source next to its hits (docs/data-sources.md).
    forPlace(params.spec) && rows.length > 0 ? note(linked(T.placeSearchCredit)) : null,
    clearable(app, params) ? group({}, row({ kind: "destructive", title: T.clearChoice, onclick: () => clear(app, params) })) : null,
  ];
}

export default {
  title: titleOf,
  enter,
  leave: giveUp,
  view,
};
