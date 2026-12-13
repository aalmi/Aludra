// "Ortsnamen", below "Diashow": whether the frame looks up the name of the place a photo was
// taken at, and at which service. The terms of the public service ask
// that an application can leave it, and for the name of its source (docs/data-sources.md).
import { group, note, row, switchRow } from "../parts.js";
import { T } from "../texts.js";
import textEntry from "./text_entry.js";

const SERVICE = "service";
const KEYS = { enabled: "place_names", service: "place_names_service" };

const stored = app => app.state.slideshow.place_names;
// The host of the service, "" (the public one) by the name of OpenStreetMap.
const serviceName = address => (address === "" ? T.placeServiceDefault : address.replace(/^https:\/\//, "").split("/")[0]);
export const lookedUp = app => app.edits.coreValue(KEYS.enabled, stored(app).enabled);

function view(app) {
  const on = lookedUp(app);
  const service = row({ title: T.placeService, value: serviceName(stored(app).service), href: app.href("slideshow", "place-names", SERVICE), chevron: true });
  return [
    group({ key: "enabled" }, switchRow({ title: T.placeNamesLookUp, on, onchange: next => app.edits.change({ [KEYS.enabled]: next }) })),
    note(T.placeNamesHint),
    on ? [group({ key: SERVICE }, service), note(T.placeServiceHint)] : null,
    note(T.placeNamesCredit),
  ];
}

// The page with the field for the address: a text setting of the frame itself.
function child(app, name) {
  if (name !== SERVICE) return null;
  const spec = { key: KEYS.service, type: "text", label: { [app.language]: T.placeService }, hint: { [app.language]: T.placeServiceEntryHint } };
  return { page: textEntry, params: { spec, stored: () => stored(app).service } };
}

export default {
  title: () => T.placeNames,
  view,
  child,
};
