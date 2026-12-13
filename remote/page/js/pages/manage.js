// "Fotos im Gerät": the uploaded photos as a grid. A tap
// selects, the bar above captions or deletes the selection.
import { post } from "../api.js";
import { shortDate } from "../formats.js";
import { dayParts } from "../frame_time.js";
import { group, note, row, status, textButton } from "../parts.js";
import { syncGrid } from "../photo_grid.js";
import { chosenPhotos, selected, toggle } from "../photo_selection.js";
import { h } from "../render.js";
import { T } from "../texts.js";
import { TIMING } from "../timing.js";
import caption from "./photo_caption.js";

const DELETE = "/api/v2/photos/delete";

// The day as recorded (`day`): worked out from `taken` with the offset of today, a photo of a
// summer night shown in the winter would carry the day before.
function photoLabel(photo, index) {
  const day = dayParts(photo.day);
  const date = day && day.year !== undefined ? shortDate(day) : "";
  const kind = photo.place && date ? "placeAndDate" : photo.place ? "place" : date ? "date" : "plain";
  return T.photoLabel[kind]({ number: index + 1, place: photo.place, date });
}

function deleteChosen(app) {
  const ids = chosenPhotos(app).map(photo => photo.id);
  return app.run("delete-photos", async () => {
    const question = { title: T.deleteTitle({ count: ids.length }), text: T.deleteText({ count: ids.length }), confirm: T.delete };
    if (!(await app.overlay.ask(question))) return;
    for (let start = 0; start < ids.length; start += TIMING.photoBatch) {
      await post(DELETE, { ids: ids.slice(start, start + TIMING.photoBatch) });
    }
    selected.clear();
    await app.connection.refresh();
  });
}

function deleteAll(app) {
  return app.run("delete-photos", async () => {
    const question = { title: T.deleteAllTitle, text: T.cardPhotosStay, confirm: T.deleteAllConfirm };
    if (!(await app.overlay.ask(question))) return;
    await post(DELETE, { all: true });
    selected.clear();
    await app.connection.refresh();
  });
}

function selectionBar(app, count) {
  const clear = () => {
    selected.clear();
    app.render();
  };
  return h(
    "div",
    { class: "selection-bar", key: "bar" },
    h("p", { role: "status" }, T.selected({ count })),
    textButton(T.deselect, { onclick: clear }),
    h("a", { class: "text-button", href: app.href("photos", "manage", "caption") }, T.caption),
    textButton(T.delete, { destructive: true, onclick: () => deleteChosen(app) }),
  );
}

// How far down the window the grid stands now, null while the page shows none.
function gridTop() {
  const node = document.querySelector(".page .photo-grid");
  return node ? node.getBoundingClientRect().top : null;
}

// The bar of the selection is higher than the hint it stands for. When it comes or goes, the
// page is scrolled by what the grid moved (it stood at `before`), so that the tiles stay under
// the finger: Safari does not hold what is in view, and no browser does at the top of a page.
function holdGrid(node, before, withBar) {
  const changed = node.withBar !== undefined && node.withBar !== withBar;
  node.withBar = withBar;
  if (changed && before !== null) node.closest(".scroll").scrollTop += node.getBoundingClientRect().top - before;
}

function grid(app, photos, withBar) {
  const ontoggle = key => {
    toggle(key);
    app.render();
  };
  const before = gridTop();
  const sync = node => {
    syncGrid(node, { photos, selected, ontoggle, label: photoLabel });
    holdGrid(node, before, withBar);
  };
  return h("div", { class: "photo-grid", key: "grid", island: true, hook: sync });
}

function view(app) {
  const list = app.photoList;
  list.sync();
  if (!list.loaded) return [status({ text: list.error || T.photosLoading, waiting: !list.error, failed: Boolean(list.error) })];
  if (list.photos.length === 0) return [status({ title: T.noPhotosTitle, text: T.noPhotosText })];
  const count = chosenPhotos(app).length;
  const several = list.photos.length > 1;
  return [
    count > 0 ? selectionBar(app, count) : h("p", { class: "note photo-hint" }, T.selectHint),
    grid(app, list.photos, count > 0),
    several ? group({ key: "all" }, row({ title: T.deleteAll, kind: "destructive", onclick: () => deleteAll(app) })) : null,
    several ? note(T.cardPhotosStay) : null,
  ];
}

export default {
  title: () => T.photosInDeviceTitle,
  view,
  // Loaded anew (after an update of the frame), the page would forget which photos are chosen.
  unsaved: () => selected.size > 0,
  child: (app, name) => (name === "caption" ? { page: caption, params: {} } : null),
};
