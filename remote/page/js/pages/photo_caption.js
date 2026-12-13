// Captioning the selected photos in the device: place and date by hand
// (`POST /api/v2/photos/caption`). A field starts with what all selected photos share. Only
// what the user changed is sent: where the photos differ a field starts empty and, left empty,
// leaves each photo what it has. A shared value that is emptied removes it from all of them.
// The day comes from the service as it was recorded (`day`), not worked out from `taken` with
// the offset of today, which put a photo of a summer night on the day before.
import { post } from "../api.js";
import { fieldRow, group, note, primaryButton } from "../parts.js";
import { chosenPhotos, selected } from "../photo_selection.js";
import { h } from "../render.js";
import { T } from "../texts.js";
import { TIMING } from "../timing.js";

const NAMES = ["place", "date"];
const fields = { place: "", date: "" };
// What each field started with, and whether the photos differed there.
const start = { place: "", date: "" };
const mixed = { place: false, date: false };

function enter(app) {
  const photos = chosenPhotos(app);
  // Opened without a selection (a reload): there is nothing to caption here.
  if (photos.length === 0) Promise.resolve().then(app.back);
  const values = { place: photos.map(photo => photo.place || ""), date: photos.map(photo => photo.day || "") };
  for (const name of NAMES) {
    mixed[name] = values[name].some(value => value !== values[name][0]);
    start[name] = mixed[name] || values[name].length === 0 ? "" : values[name][0];
    fields[name] = start[name];
  }
}

// What the request says about one part: the new text ("" removes it), or null to leave each
// photo as it is.
function wanted(name) {
  const value = name === "place" ? fields.place.trim() : fields.date;
  return value === start[name] ? null : value;
}

function apply(app) {
  const ids = chosenPhotos(app).map(photo => photo.id);
  const place = wanted("place");
  const date = wanted("date");
  if (place === null && date === null) {
    app.back();
    return null;
  }
  const here = app.here();
  return app.run("caption-photos", async () => {
    // The service takes a limited number of ids at a time (as for deleting).
    let captioned = 0;
    for (let first = 0; first < ids.length; first += TIMING.photoBatch) {
      const answer = await post("/api/v2/photos/caption", { ids: ids.slice(first, first + TIMING.photoBatch), place, date });
      captioned += answer.captioned;
    }
    app.overlay.notify(place || date ? T.captionApplied({ count: captioned }) : T.captionRemoved({ count: captioned }));
    app.backFrom(here);
    selected.clear();
    await app.connection.refresh();
  });
}

function view(app) {
  const submit = event => {
    event.preventDefault();
    apply(app);
  };
  const set = name => event => {
    fields[name] = event.target.value;
    // The sentence in the empty field for the day goes with the first day chosen.
    if (name === "date") app.render();
  };
  return [
    h(
      "form",
      { onsubmit: submit },
      group(
        null,
        fieldRow({ label: T.captionPlace, input: { value: fields.place, placeholder: mixed.place ? T.captionPlaceMixed : T.captionPlacePlaceholder, maxlength: "80", autocapitalize: "words", "data-autofocus": "true", oninput: set("place") } }),
        fieldRow({ label: T.captionDate, input: { type: "date", value: fields.date, placeholder: T.captionDatePlaceholder, oninput: set("date") } }),
      ),
      note(mixed.place || mixed.date ? T.captionSelectedMixedHint : T.captionSelectedHint),
      primaryButton({ text: T.apply, type: "submit", off: app.busy("caption-photos") }),
    ),
  ];
}

export default {
  title: app => T.captionSelectedTitle({ count: chosenPhotos(app).length }),
  enter,
  view,
  // Loaded anew (after an update of the frame), the page would have no selection to caption.
  unsaved: () => selected.size > 0,
};
