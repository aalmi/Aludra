// Section "Fotos": adding photos, and what the slideshow
// holds. A caption is given to chosen photos only, on the page of the photos in the device.
import { count as countText } from "../formats.js";
import { group, heading, note, primaryButton, row, storageText, textButton } from "../parts.js";
import { h } from "../render.js";
import { T } from "../texts.js";
import manage from "./manage.js";

const ACCEPTED = "image/*,.heic,.heif";
// Where earlier versions of the page kept place and date of a caption for new photos.
const ONCE_STORED = ["aludra-caption-place", "aludra-caption-date"];
let fileInput = null;

// What an earlier page left in the browser goes: nothing reads it any more.
function forgetStoredCaption() {
  try {
    for (const name of ONCE_STORED) localStorage.removeItem(name);
  } catch {
    // Storage switched off (private mode): nothing was kept.
  }
}

forgetStoredCaption();

function filesChosen(app, event) {
  const files = Array.from(event.target.files);
  event.target.value = "";
  app.uploads.start(files);
}

function progressRow(app) {
  const { number, total, done } = app.uploads.running;
  const text = total === 1 ? T.uploadingOne : T.uploadingOf({ number, total });
  const percent = Math.round(done * 100);
  return group(
    { key: "progress" },
    h(
      "div",
      { class: "row" },
      h("span", null, text),
      h("span", { class: "progress", role: "progressbar", "aria-label": text, "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": percent }, h("i", { style: { "--done": done } })),
      textButton(T.cancel, { "aria-label": T.cancelUpload, onclick: app.uploads.cancel }),
    ),
  );
}

// What the last run brought: why it stopped early, how many were added, and which files were
// not and why.
function resultNote(result) {
  if (result === null) return null;
  const { stopped } = result;
  const parts = [
    result.cancelled ? T.uploadCancelled : "",
    stopped ? T.uploadStopped({ name: stopped.name, reason: stopped.reason, count: stopped.rest }) : "",
    result.added > 0 ? T.photosAdded({ count: result.added }) : "",
    result.failures.length > 0 ? T.photosNotAdded({ failures: result.failures.join(" ") }) : "",
  ];
  return note(parts.filter(Boolean).join(" "), { failed: stopped !== null || result.failures.length > 0, live: true });
}

function upload(app) {
  const running = app.uploads.running !== null;
  return [
    primaryButton({ text: T.addPhotos, off: running, onclick: () => fileInput.click() }),
    h("input", {
      type: "file",
      class: "file-input",
      multiple: true,
      accept: ACCEPTED,
      tabindex: "-1",
      "aria-hidden": "true",
      onchange: event => filesChosen(app, event),
      hook: node => {
        fileInput = node;
      },
    }),
    running ? progressRow(app) : null,
    resultNote(app.uploads.result),
  ];
}

function counts(app) {
  const { slideshow, device } = app.state;
  const { count, internal } = slideshow.photos;
  const card = device.storage.card;
  return [
    heading(T.inTheSlideshow),
    group(
      null,
      row({ title: T.photosTotal, value: T.photoCount({ count }) }),
      row({ title: T.photosInDevice, value: T.photoCount({ count: internal }), href: app.href("photos", "manage"), chevron: true }),
      row({ title: card === "usb" ? T.photosOnStick : T.photosOnCard, value: card ? T.photoCount({ count: count - internal }) : T.notPluggedIn }),
    ),
    group(null, row({ title: T.freeSpaceInDevice, value: storageText(device.storage.free_mb) })),
  ];
}

export default {
  name: "photos",
  title: () => T.sectionPhotos,
  value: app => countText(app.state.slideshow.photos.count),
  view: app => [upload(app), counts(app)],
  child: (app, name) => (name === "manage" ? { page: manage, params: {} } : null),
};
